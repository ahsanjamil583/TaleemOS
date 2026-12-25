import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import type { StudentHistory, StudentRegister } from "../../generated/schema"
import { read, write, useSave } from "./api"
import { Placement } from "./Applications"
import { Feedback } from "./Website"

type Scope={school:string,actor:string}
export function History({school,actor,student}:Scope & {student:string}){
 const base="/schools/"+school+"/students/"+student
 const q=useQuery({queryKey:["admissions",actor,base],queryFn:read<StudentHistory>(base+"/history")})
 const save=useSave()
 const [kind,setKind]=useState("transfer")
 if(!q.data)return <p>{q.error?.message??"Loading history…"}</p>
 const h=q.data,latest=h.placements[0]
 const names=new Map(h.sections.map(x=>[x.id,x.label]))
 return <div className="intake"><details><summary>Class history and changes</summary>
 {!latest&&<p>No placement yet</p>}
 {h.placements.map(p=><article key={p.id}>
 <h3>{names.get(p.section_id)} · Roll {p.roll_no}</h3><p>{p.starts_on} – {p.ends_on??"open"}</p>
 {h.attendance.filter(m=>m.enrolment_id===p.id).map((m,i)=><span className="mr-3" key={i}>{m.day} · {m.status}</span>)}
 </article>)}
 {h.movements.map(m=><p key={m.id}>{m.effective_on} · {m.kind} · {m.reason}</p>)}
 {latest&&<form key={h.version} onSubmit={e=>{
 e.preventDefault()
 const data=Object.fromEntries(new FormData(e.currentTarget))
 save.mutate(async()=>{
 await write(base+"/movements",{...data,expected_version:h.version,enrolment_id:latest.id,kind})
 return "Change recorded"
 })
 }}>
 <label>Change<select value={kind} onChange={e=>setKind(e.target.value)}>
 {["transfer","withdrawal","readmission","graduation"].map(v=><option key={v}>{v}</option>)}</select></label>
 <label>Effective date<input type="date" name="effective_on" required/></label>
 {["transfer","readmission"].includes(kind)&&<Placement sections={h.sections}/>}
 <label>Reason<textarea name="reason" dir="auto" required maxLength={500}/></label>
 <button disabled={save.isPending}>Record change</button></form>}
 <Feedback save={save}/></details></div>
}

const columns=["Date","Admission no.","Student","Section","Event","Reason"]
function exportRows(rows:string[][],kind:string){
 const csv=[columns,...rows].map(row=>row.map(cell=>{
 const text=/^\s*[=+@-]/.test(cell)?"'"+cell:cell
 return '"'+text.replaceAll('"','""')+'"'
 }).join(",")).join("\r\n")
 const link=document.createElement("a")
 link.href=URL.createObjectURL(new Blob(["\ufeff",csv],{type:"text/csv;charset=utf-8"}))
 link.download=kind+".csv"
 link.click()
 setTimeout(()=>URL.revokeObjectURL(link.href),1000)
}
export function Registers({school,actor}:Scope){
 const [filters,setFilters]=useState({kind:"admissions",query:""})
 const path="/schools/"+school+"/student-registers/"+filters.kind+"?"+filters.query
 const q=useQuery({queryKey:["admissions",actor,path],queryFn:read<StudentRegister>(path)})
 const rows=(q.data?.entries??[]).map(e=>[e.day,e.admission_no,e.name,e.section,e.kind,e.reason??""])
 const classes=new Map(q.data?.sections.map(s=>[s.class_id,s.class_name]))
 return <div className="intake"><details><summary>Student registers</summary>
 <form className="grid gap-2 sm:grid-cols-2" onSubmit={e=>{
 e.preventDefault()
 const data=new FormData(e.currentTarget)
 const params=new URLSearchParams()
 data.forEach((v,k)=>{if(v&&k!=="kind")params.set(k,String(v))})
 const next={kind:String(data.get("kind")),query:params.toString()}
 if(next.kind===filters.kind&&next.query===filters.query)void q.refetch()
 else setFilters(next)
 }}>
 <label>Register<select name="kind">{["admissions","withdrawals","active","graduations"].map(k=><option key={k}>{k}</option>)}</select></label>
 <label>Class<select name="class_id"><option value="">All classes</option>{Array.from(classes,([id,name])=><option value={id} key={id}>{name}</option>)}</select></label>
 <label>Section<select name="section_id"><option value="">All sections</option>{q.data?.sections.map(s=><option value={s.id} key={s.id}>{s.label}</option>)}</select></label>
 <label>From<input type="date" name="start"/></label><label>Through / active as of<input type="date" name="end"/></label>
 <button>Apply filters</button></form>
 {q.error?.message??(q.data?<><button onClick={()=>window.print()}>Print</button>
 <button onClick={()=>exportRows(rows,filters.kind)}>Download CSV</button>
 <section className="register-print overflow-auto"><h2 className="capitalize">{filters.kind} · {q.data.total} records</h2>
 {!rows.length&&<p>No matching records</p>}
 <table className="w-full text-left text-sm"><thead><tr>{columns.map(k=><th key={k}>{k}</th>)}</tr></thead>
 <tbody>{rows.map((r,i)=><tr className="border-t" key={i}>{r.map((c,j)=><td className="p-2" dir="auto" key={j}>{c}</td>)}</tr>)}</tbody></table></section></>:"Loading register…")}
 </details></div>
}
