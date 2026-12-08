from pathlib import Path
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
from app.db import connection

def export_run(run_id:str, output_dir="reports"):
    Path(output_dir).mkdir(exist_ok=True); path=Path(output_dir)/f"run_{run_id}.pdf"
    with connection() as (conn,kind):
        if kind=="postgres":
            with conn.cursor() as cur:
                cur.execute("SELECT goal,status,total_tokens,created_at FROM runs WHERE id=%s",(run_id,)); run=cur.fetchone()
                cur.execute("SELECT step_no,action,observation,status,tokens FROM agent_steps WHERE run_id=%s ORDER BY step_no",(run_id,)); steps=cur.fetchall()
        else:
            run=conn.execute("SELECT goal,status,total_tokens,created_at FROM runs WHERE id=?",(run_id,)).fetchone()
            steps=conn.execute("SELECT step_no,action,observation,status,tokens FROM agent_steps WHERE run_id=? ORDER BY step_no",(run_id,)).fetchall()
    if not run: raise ValueError("Run not found")
    styles=getSampleStyleSheet(); story=[Paragraph("Business Operations Agent – Run Audit Report",styles["Title"]),Spacer(1,12),Paragraph(f"Run: {run_id}",styles["BodyText"]),Paragraph(f"Goal: {run[0]}",styles["BodyText"]),Paragraph(f"Status: {run[1]} | Tokens: {run[2]}",styles["BodyText"]),Spacer(1,16)]
    data=[["Step","Action","Observation","Status","Tokens"]]
    for s in steps: data.append([str(s[0]),str(s[1]),str(s[2])[:500],str(s[3]),str(s[4])])
    table=Table(data,repeatRows=1,colWidths=[35,75,280,65,45]); table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#243B53")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.4,colors.grey),("VALIGN",(0,0),(-1,-1),"TOP")])); story.append(table)
    SimpleDocTemplate(str(path),pagesize=A4).build(story); return str(path)
