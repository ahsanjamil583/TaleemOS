import { ApplicationDesk, Apply } from "./Applications"
import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import type { Editor, PageContent, PublicSite, Queue, Reference, SchoolContextResponse } from "../../generated/schema"
import {read,write,useSave} from "./api"
import "./office.css"

export type OfficeProps={school:SchoolContextResponse,actor:string}
const fields=["information","facilities","fees","notices","contact"] as const
export function Feedback({save}:{save:ReturnType<typeof useSave>}){
 return <p role="status">{save.isPending?"Saving…":save.error?.message??save.data}</p>
}
function Preview({name,page}:PublicSite){
 return <article style={{borderTop:"6px solid "+page.color}}><h1 dir="auto">{name}</h1>
 {fields.map(k=>page[k]&&<section key={k}><h3 className="capitalize">{k}</h3><p dir="auto" className="whitespace-pre-wrap">{page[k]}</p></section>)}</article>
}
function ContactForm({base,staff=false}:{base:string,staff?:boolean}){
 const save=useSave()
 return <form onSubmit={e=>{
 e.preventDefault()
 const form=e.currentTarget, data=new FormData(form)
 save.mutate(async()=>{
 const r=await write<Reference>(base+"/enquiries",{...Object.fromEntries(data),consent:data.has("consent")})
 form.reset()
 return "Recorded · Private reference "+r.reference
 })
 }}>
 <h2>{staff?"Record enquiry":"Contact the school"}</h2>
 {staff&&<label>Source<select name="source"><option>call</option><option>visit</option><option>referral</option></select></label>}
 <label>Name<input required name="name" minLength={2} dir="auto"/></label>
 <label>Phone<input required type="tel" name="phone" minLength={7} maxLength={30}/></label>
 <label>Message<textarea required name="message" maxLength={1500} dir="auto"/></label>
 <label><input type="checkbox" name="consent"/> Permission to call back</label>
 <button disabled={save.isPending}>Send enquiry</button><Feedback save={save}/></form>
}
export function PublicPage({slug}:{slug:string}){
 const base="/public/"+encodeURIComponent(slug)
 const q=useQuery({queryKey:["site",slug],queryFn:read<PublicSite>(base),enabled:/^[a-zA-Z0-9_-]+$/.test(slug)})
 return <main className="intake">{q.data?<><Preview {...q.data}/><Apply base={base}/><ContactForm base={base}/></>:q.isLoading?"Loading…":"Page unavailable"}</main>
}
function EditorPanel({school,actor}:OfficeProps){
 const path="/schools/"+school.school_id+"/website"
 const q=useQuery({queryKey:["admissions",actor,path],queryFn:read<Editor>(path)})
 const [draft,setDraft]=useState<{page:PageContent,version:number}>()
 const save=useSave()
 if(!q.data)return <p>{q.error?.message??"Loading website…"}</p>
 const page=draft?.page??q.data.draft??{information:"",fees:"",facilities:"",notices:"",contact:"",color:school.branding?.primary_color??"#047857"}
 const expected_version=draft?.version??q.data.version
 return <details><summary>Website editor</summary>
 <div className="grid gap-4 md:grid-cols-2">
 <form onSubmit={e=>{e.preventDefault();save.mutate(async()=>{
 await write(path,{content:page,expected_version},"PUT");setDraft(undefined);return "Draft saved"
 })}}>
 {[...fields,"color" as const].map(k=><label className="capitalize" key={k}>{k}
 <textarea dir="auto" disabled={save.isPending} required={["information","contact","color"].includes(k)} value={page[k]} onChange={e=>setDraft({page:{...page,[k]:e.target.value},version:expected_version})}/></label>)}
 <button disabled={save.isPending}>Save draft</button>
 <button type="button" disabled={!!draft||!q.data.draft||save.isPending} onClick={()=>save.mutate(async()=>{
 await write(path+"/publish",{expected_version});return "Published"
 })}>Publish saved draft</button><Feedback save={save}/>
 {q.data.published&&<a href={"/public/"+school.school_slug}>View public site</a>}</form>
 <div><h2>Draft preview</h2><Preview name={school.school_name} page={page}/></div></div></details>
}
function Enquiries({school,actor}:OfficeProps){
 const base="/schools/"+school.school_id
 const [mine,setMine]=useState(false),[cursor,setCursor]=useState("")
 const path=base+"/enquiries"
 const q=useQuery({queryKey:["admissions",actor,path,mine,cursor],queryFn:read<Queue>(path+"?mine="+mine+(cursor?"&cursor="+cursor:""))})
 const save=useSave()
 return <details open><summary>Enquiries</summary>
 <details><summary>New call, visit or referral</summary><ContactForm base={base} staff/></details>
 <button onClick={()=>{setMine(!mine);setCursor("")}}>{mine?"All enquiries":"My callbacks"}</button>
 {q.error?.message??(q.data?<><p>{q.data.total} enquiries · {q.data.applied} applied · {q.data.enrolled} enrolled</p>
 <Feedback save={save}/>
 {!q.data.items.length&&<p>No matching enquiries</p>}
 {q.data.items.map(r=><form key={r.id+r.version} onSubmit={e=>{
 e.preventDefault();const d=new FormData(e.currentTarget)
 save.mutate(async()=>{await write(path+"/"+r.id,{owner_id:d.get("owner")||null,follow_up:d.get("date")||null,expected_version:r.version},"PUT");return "Assignment saved"})
 }}>
 <h3>{r.name} · {r.phone} · {r.stage} {r.notes.length>1&&" · Repeat"}</h3>
 {r.notes.map(n=><p key={n.reference} dir="auto">{n.source} · {n.message}<br/><small>{n.reference}</small></p>)}
 <label>Officer<select name="owner" defaultValue={r.owner_id??""}><option value="">Unassigned</option>
 {q.data?.officers.map(o=><option key={o.id} value={o.id}>{o.name}</option>)}</select></label>
 <label>{r.consent?"Next callback":"No callback consent"}<input disabled={!r.consent||r.stage==="enrolled"} name="date" type="date" defaultValue={r.follow_up??""}/></label>
 <button disabled={save.isPending}>Save follow-up</button></form>)}
 {cursor&&<button onClick={()=>setCursor("")}>First page</button>}
 {q.data.next_cursor&&<button onClick={()=>setCursor(q.data?.next_cursor??"")}>Next page</button>}</>:"Loading…")}</details>
}
export function Admissions(props:OfficeProps){
 return <main className="intake"><h1>Admissions</h1>
 {props.school.school_permissions?.includes("setup.manage")&&<EditorPanel {...props}/>}
 {props.school.school_permissions?.includes("students.manage")?<><ApplicationDesk {...props}/><Enquiries {...props}/></>:props.school.school_permissions?.includes("setup.manage")?<Apply base={"/schools/"+props.school.school_id} props={props}/>:"School-wide access required"}
 </main>
}
