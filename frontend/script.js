
const goalForm = document.getElementById("goalForm");
const goalInput = document.getElementById("goalInput");
const launchButton = document.getElementById("launchButton");

const replayButton = document.getElementById("replayButton");
const replayStatus = document.getElementById("replayStatus");
const replayTimeline = document.getElementById("replayTimeline");

let currentRunId = null;
let pollTimer = null;
let lastStepSignature = "";
let lastApprovalSignature = "";
let reviewingActions = new Set();

const terminalStatuses = [
    "completed",
    "blocked",
    "limit_reached",
    "failed"
];


// --------------------------------------------------
// HELPERS
// --------------------------------------------------

function updateText(id, value) {
    document.getElementById(id).textContent = value ?? "";
}

function setConnection(message) {
    updateText("connectionStatus", message);
}

function pretty(value) {
    if (typeof value === "string") {
        try {
            return JSON.stringify(JSON.parse(value), null, 2);
        } catch {
            return value;
        }
    }

    return JSON.stringify(value, null, 2);
}

async function apiRequest(url, options = {}) {
    const response = await fetch(url, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...(options.headers || {})
        }
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        throw new Error(
            data.detail || data.message || "Request failed"
        );
    }

    return data;
}

function setEmptyMessage(container, message) {
    container.replaceChildren();

    const paragraph = document.createElement("p");
    paragraph.className = "empty-state compact";
    paragraph.textContent = message;

    container.appendChild(paragraph);
}

function resetReplay() {
    replayButton.disabled = true;
    replayStatus.textContent = "Launch a mission to enable replay.";

    setEmptyMessage(
        replayTimeline,
        "Historical mission events will appear here."
    );
}


// --------------------------------------------------
// START A NEW MISSION
// --------------------------------------------------

goalForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const goal = goalInput.value.trim();

    if (goal.length < 3) {
        alert("Please enter a valid goal.");
        return;
    }

    stopPolling();

    currentRunId = null;
    lastStepSignature = "";
    lastApprovalSignature = "";
    reviewingActions.clear();

    resetReplay();

    launchButton.disabled = true;
    launchButton.textContent = "LAUNCHING...";

    setConnection("INITIALIZING MISSION");

    updateText("runStatus", "INITIALIZING");
    updateText("stepCount", "0");
    updateText("tokenCount", "0");
    updateText("costCount", "N/A");

    updateText("activeGoal", goal);
    updateText("finalAnswer", "Agent execution in progress...");

    setEmptyMessage(
        document.getElementById("timeline"),
        "Preparing your mission..."
    );

    setEmptyMessage(
        document.getElementById("approvalContent"),
        "Checking pending actions..."
    );

    updateText(
        "safetyMessage",
        "Monitoring agent execution."
    );

    try {
        const data = await apiRequest("/ui/runs", {
            method: "POST",
            body: JSON.stringify({ goal })
        });

        currentRunId = data.run_id;

        if (!currentRunId) {
            throw new Error("Agent did not return a run ID.");
        }

        replayButton.disabled = false;
        replayStatus.textContent = "Mission available for replay.";

        updateText("runStatus", data.status.toUpperCase());

        startPolling();

    } catch (error) {
        setConnection("CONNECTION ERROR");

        updateText("runStatus", "ERROR");
        updateText("finalAnswer", error.message);
        updateText("safetyMessage", error.message);

        document.getElementById("safetyMessage")
            .className = "error-text";

    } finally {
        launchButton.disabled = false;
        launchButton.textContent = "✦ LAUNCH MISSION";
    }
});


// --------------------------------------------------
// POLLING
// --------------------------------------------------

function startPolling() {
    stopPolling();

    refreshRun();

    pollTimer = setInterval(refreshRun, 1000);
}

function stopPolling() {
    if (pollTimer !== null) {
        clearInterval(pollTimer);
        pollTimer = null;
    }
}


// --------------------------------------------------
// FETCH RUN DETAILS
// --------------------------------------------------

async function refreshRun() {
    if (!currentRunId) return;

    try {
        const data = await apiRequest(
            `/runs/${encodeURIComponent(currentRunId)}`
        );

        const run = data.run;
        const steps = data.steps || [];
        const pendingActions = data.pending_actions || [];
        const state = run.state || {};

        updateText("runStatus", run.status.toUpperCase());
        updateText("stepCount", steps.length);
        updateText("tokenCount", run.total_tokens ?? 0);

        // Actual model pricing is not available yet.
        updateText("costCount", "N/A");

        updateText("activeGoal", run.goal);

        renderTimeline(steps);
        renderApproval(pendingActions);
        renderFinalAnswer(run, state);
        renderSafety(run, steps);

        if (terminalStatuses.includes(run.status)) {
            setConnection("MISSION FINISHED");
            stopPolling();

        } else if (run.status === "paused") {
            setConnection("AWAITING HUMAN APPROVAL");

        } else {
            setConnection("LIVE MISSION FEED");
        }

    } catch (error) {
        setConnection("RECONNECTING...");

        console.error(
            "Unable to retrieve agent execution:",
            error
        );
    }
}


// --------------------------------------------------
// EXECUTION TIMELINE
// --------------------------------------------------

function renderTimeline(steps) {
    const timeline = document.getElementById("timeline");
    const signature = JSON.stringify(steps);

    if (signature === lastStepSignature) {
        return;
    }

    lastStepSignature = signature;
    timeline.replaceChildren();

    if (!steps.length) {
        setEmptyMessage(
            timeline,
            "Agent is preparing the execution plan..."
        );
        return;
    }

    steps.forEach((step) => {
        const card = document.createElement("article");
        card.className = "step-card";

        const top = document.createElement("div");
        top.className = "step-top";

        const number = document.createElement("span");
        number.className = "step-number";
        number.textContent = `STEP ${step.step_no}`;

        const status = document.createElement("span");
        status.className = "step-status";
        status.textContent = step.status || "Recorded";

        top.append(number, status);

        const heading = document.createElement("h3");
        heading.textContent = step.action || "Agent Activity";

        const thought = document.createElement("p");
        thought.textContent =
            step.thought || "Agent execution event";

        const tool = document.createElement("p");
        tool.textContent = `Tool: ${step.action || "None"}`;

        const input = document.createElement("pre");
        input.textContent =
            `Arguments:\n${pretty(step.input_json || {})}`;

        const observation = document.createElement("p");
        observation.textContent =
            `Result: ${step.observation || "Waiting for result..."}`;

        const meta = document.createElement("div");
        meta.className = "step-meta";
        meta.textContent =
            `Tokens: ${step.tokens ?? 0} | ${step.timestamp || ""}`;

        card.append(
            top,
            heading,
            thought,
            tool,
            input,
            observation,
            meta
        );

        timeline.appendChild(card);
    });
}


// --------------------------------------------------
// HUMAN APPROVAL
// --------------------------------------------------

function renderApproval(actions) {
    const area = document.getElementById("approvalContent");

    const pending = actions.filter(
        action => action.status === "pending"
    );

    const signature = JSON.stringify(
        pending.map(action => ({
            id: action.id,
            tool: action.tool_name,
            status: action.status
        }))
    );

    if (signature === lastApprovalSignature) {
        return;
    }

    lastApprovalSignature = signature;
    area.replaceChildren();

    if (!pending.length) {
        setEmptyMessage(area, "No pending actions.");
        return;
    }

    pending.forEach((action) => {
        const card = document.createElement("div");
        card.className = "approval-item";

        const title = document.createElement("h3");
        title.textContent =
            `Approval required: ${action.tool_name}`;

        const description = document.createElement("p");
        description.textContent =
            "This operation is waiting for human approval.";

        const buttons = document.createElement("div");
        buttons.className = "approval-buttons";

        const approve = document.createElement("button");
        approve.textContent = "APPROVE";

        const reject = document.createElement("button");
        reject.textContent = "REJECT";
        reject.className = "reject-button";

        approve.addEventListener("click", () => {
            reviewAction(
                action.id,
                "approve",
                approve,
                reject
            );
        });

        reject.addEventListener("click", () => {
            reviewAction(
                action.id,
                "reject",
                approve,
                reject
            );
        });

        buttons.append(approve, reject);
        card.append(title, description, buttons);
        area.appendChild(card);
    });
}


// --------------------------------------------------
// SUBMIT APPROVAL OR REJECTION
// --------------------------------------------------

async function reviewAction(
    actionId,
    decision,
    approveButton,
    rejectButton
) {
    if (reviewingActions.has(actionId)) {
        return;
    }

    reviewingActions.add(actionId);

    approveButton.disabled = true;
    rejectButton.disabled = true;

    setConnection("PROCESSING APPROVAL");

    try {
        await apiRequest(
            `/actions/${encodeURIComponent(actionId)}/${decision}`,
            {
                method: "POST",
                body: JSON.stringify({
                    reviewer: "Dashboard Reviewer",
                    reason:
                        `Decision submitted through NOVA dashboard: ${decision}`
                })
            }
        );

        lastApprovalSignature = "";
        lastStepSignature = "";

        await refreshRun();

    } catch (error) {
        alert(`Approval operation failed: ${error.message}`);

        approveButton.disabled = false;
        rejectButton.disabled = false;

    } finally {
        reviewingActions.delete(actionId);
    }
}


// --------------------------------------------------
// FINAL RESULT
// --------------------------------------------------

function renderFinalAnswer(run, state) {
    const output = document.getElementById("finalAnswer");

    if (run.status === "blocked") {
        output.textContent =
            "Request blocked by the safety guard.\n\n" +
            (state.error || "The input guard rejected this request.");
        return;
    }

    if (run.status === "failed") {
        output.textContent =
            state.error || "Agent execution failed.";
        return;
    }

    if (run.status === "paused") {
        output.textContent =
            "MISSION PAUSED\n\nWaiting for human approval.";
        return;
    }

    if (run.status === "running") {
        output.textContent =
            "Mission in progress...\n\nWaiting for agent results.";
        return;
    }

    if (
        run.status === "completed" ||
        run.status === "limit_reached"
    ) {
        const results = state.results || [];
        output.textContent = pretty(results);

        if (run.status === "limit_reached") {
            output.textContent +=
                "\n\nExecution stopped: configured limit reached.";
        }
        return;
    }

    output.textContent = "Waiting for mission results.";
}


// --------------------------------------------------
// SAFETY STATUS
// --------------------------------------------------

function renderSafety(run, steps) {
    const message = document.getElementById("safetyMessage");

    if (run.status === "blocked") {
        message.textContent =
            "Security guard blocked the request.";
        message.className = "error-text";
        return;
    }

    const blocked = steps.some(
        step => step.status === "blocked"
    );

    if (blocked) {
        message.textContent =
            "A blocked operation was detected.";
        message.className = "error-text";
        return;
    }

    if (run.status === "failed") {
        message.textContent =
            "Agent execution encountered an error.";
        message.className = "error-text";
        return;
    }

    message.textContent =
        "Safety monitoring active. No blocked operation reported.";
    message.className = "success-text";
}


// --------------------------------------------------
// MISSION REPLAY
// --------------------------------------------------

replayButton.addEventListener("click", loadMissionReplay);

async function loadMissionReplay() {
    if (!currentRunId) {
        replayStatus.textContent = "No mission selected.";
        return;
    }

    replayButton.disabled = true;
    replayStatus.textContent = "Loading historical mission events...";

    setEmptyMessage(
        replayTimeline,
        "Retrieving audit trail..."
    );

    try {
        const data = await apiRequest(
            `/runs/${encodeURIComponent(currentRunId)}/replay`
        );

        renderReplay(data);

        replayStatus.textContent =
            `${data.event_count ?? (data.timeline || []).length} events loaded · READ ONLY`;

    } catch (error) {
        replayStatus.textContent = "Unable to load mission replay.";

        setEmptyMessage(
            replayTimeline,
            error.message
        );

    } finally {
        replayButton.disabled = false;
    }
}


function addReplayField(card, label, value) {
    if (
        value === null ||
        value === undefined ||
        value === ""
    ) {
        return;
    }

    const paragraph = document.createElement("p");
    paragraph.textContent = `${label}: ${value}`;
    card.appendChild(paragraph);
}


function addReplayBlock(card, label, value) {
    if (
        value === null ||
        value === undefined ||
        value === ""
    ) {
        return;
    }

    const heading = document.createElement("p");
    heading.textContent = label;

    const pre = document.createElement("pre");

    if (typeof value === "string") {
        pre.textContent = value;
    } else {
        pre.textContent = pretty(value);
    }

    card.append(heading, pre);
}


function renderReplay(data) {
    const events = data.timeline || [];

    replayTimeline.replaceChildren();

    if (!events.length) {
        setEmptyMessage(
            replayTimeline,
            "No audit events were recorded for this mission."
        );
        return;
    }

    events.forEach((event, index) => {
        const card = document.createElement("article");
        card.className = "replay-event";

        const header = document.createElement("div");
        header.className = "replay-event-header";

        const title = document.createElement("strong");
        title.textContent =
            `EVENT ${index + 1}`;

        const type = document.createElement("span");
        type.className = "replay-event-type";
        type.textContent =
            String(event.event_type || "AUDIT EVENT").replaceAll("_", " ").toUpperCase();

        header.append(title, type);

        const heading = document.createElement("h4");
        heading.textContent =
            event.action ||
            event.tool_name ||
            event.event_type ||
            "Recorded Activity";

        card.append(header, heading);

        addReplayField(card, "Status", event.status);
        addReplayField(card, "Decision", event.decision);
        addReplayField(card, "Tool", event.tool_name || event.action);
        addReplayField(card, "Timestamp", event.timestamp);

        addReplayField(card, "Thought", event.thought);
        addReplayField(card, "Reason", event.reason);
        addReplayField(card, "Reviewer", event.reviewer);

        addReplayBlock(
            card,
            "Inputs",
            event.inputs ?? event.input_json
        );

        addReplayBlock(
            card,
            "Observation",
            event.observation
        );

        addReplayField(card, "Tokens", event.tokens);

        const meta = document.createElement("div");
        meta.className = "replay-meta";
        meta.textContent = "Historical record · Read only";

        card.appendChild(meta);
        replayTimeline.appendChild(card);
    });
}


// --------------------------------------------------
// INITIAL STATE
// --------------------------------------------------

resetReplay();
