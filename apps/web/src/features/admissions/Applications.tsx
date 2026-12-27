import {useState} from "react"
import {useQuery} from "@tanstack/react-query"
import type {Applications,Candidate,FormConfig,FormField,Reference,Scan,SectionOption} from "../../generated/schema"
import {read,write,fileUrl,fileContent,useSave} from "./api"
import {Feedback,type OfficeProps} from "./Website"

function Configure({config,path}:{config:FormConfig,path:string}){
 const [fields,setFields]=useState(config.definition.fields)
 const save=useSave()
 return <details><summary>Configure application form</summary>
 <form onSubmit={e=>{
 e.preventDefault()
 const d=new FormData(e.currentTarget)
 const documents=String(d.get("docs")).split("\n").map(v=>v.trim()).filter(Boolean)
 const definition={fields,documents,review_days:Number(d.get("days"))}
 save.mutate(async()=>{await write(path,{version:config.version,definition},"PUT");return "Form updated"})
 }}>
 {fields.map((field,i)=>{
 function change(values:Partial<FormField>){setFields(fields.map((f,j)=>j===i?{...f,...values}:f))}
 return <fieldset key={i} className="border-b py-2">
 <label>Field name<input required value={field.label} dir="auto" onChange={e=>change({label:e.target.value})}/></label>
 <label>Type<select value={field.kind} onChange={e=>change({kind:e.target.value as FormField["kind"],options:[]})}>
 {["text","date","checkbox","dropdown"].map(t=><option key={t}>{t}</option>)}</select></label>
 {field.kind==="dropdown"&&<label>Options, one per line<textarea required value={field.options?.join("\n")} onChange={e=>change({options:e.target.value.split("\n")})}/></label>}
 <label><input type="checkbox" checked={field.required} onChange={e=>change({required:e.target.checked})}/> Required</label>
 <button type="button" onClick={()=>setFields(fields.filter((_,j)=>i!==j))}>Remove</button></fieldset>
 })}
 <button type="button" onClick={()=>setFields([...fields,{label:"",kind:"text",required:false}])}>Add field</button>
 <label>Required documents, one per line<textarea dir="auto" name="docs" defaultValue={config.definition.documents.join("\n")}/></label>
 <label>Days until review<input required name="days" type="number" min={1} max={180} defaultValue={config.definition.review_days}/></label>
 <button disabled={save.isPending}>Update live form</button><Feedback save={save}/></form></details>
}

const MAX_FILE_MB=5
/** One form for every outstanding document, so no chosen file is lost or left behind. */
function Uploads({path,labels,reference}:{path:string,labels:string[],reference?:string}){
 const save=useSave()
 const [done,setDone]=useState<string[]>([])
 const [chosen,setChosen]=useState<Record<string,File>>({})
 const open=labels.filter(k=>!done.includes(k))
 const ready=open.filter(k=>chosen[k])
 async function send(label:string){
 const file=chosen[label]
 if(file.size>MAX_FILE_MB*1024*1024)return label+" · not uploaded: the file is larger than "+MAX_FILE_MB+" MB"
 try{
 const scan=await write<Scan>(path+"/documents",{label,filename:file.name,content_type:file.type,content_base64:await fileContent(file)},"POST",crypto.randomUUID(),reference?{"Application-Reference":reference}:{})
 if(scan.status!=="approved")return label+" · not accepted: choose a real PDF, PNG or JPEG file"
 setDone(old=>[...old,label])
 return label+" · uploaded"
 }catch(e){return label+" · not uploaded: "+(e instanceof Error?e.message:"try again")}
 }
 return <>{open.length>0&&<form onSubmit={e=>{
 e.preventDefault()
 save.mutate(async()=>{
 const results:string[]=[]
 for(const label of ready)results.push(await send(label))
 return results.join("\n")
 })
 }}>
 {open.map(label=><label key={label}>{label} · PDF, PNG or JPEG, up to {MAX_FILE_MB} MB<input type="file" accept=".pdf,.png,.jpeg,.jpg" disabled={save.isPending} onChange={e=>{
 const file=e.target.files?.[0]
 setChosen(old=>{const next={...old};if(file)next[label]=file;else delete next[label];return next})
 }}/></label>)}
 <button disabled={save.isPending||!ready.length}>{ready.length?`Upload ${ready.length} chosen ${ready.length===1?"document":"documents"}`:"Choose files to upload"}</button></form>}
 <div className="whitespace-pre-line"><Feedback save={save}/></div></>
}

/** Admissions cannot be sent for approval until the school has said who approves them. */
function ApproverSetup({path}:{path:string}){
 const save=useSave()
 return <form onSubmit={e=>{
 e.preventDefault()
 const d=new FormData(e.currentTarget)
 save.mutate(async()=>{
 await write(path,{domain:"admissions",name:"Admission approval",mode:"direct",allow_self_approval:d.has("self"),expiry_hours:72,
 steps:[{step_order:1,role_code:d.get("role"),permission_key:"setup.manage"}]})
 return "Saved"
 })
 }}><h3>Choose who approves admissions</h3>
 <p>This is needed once, before the first application can be sent for approval.</p>
 <label>Approver<select name="role"><option value="owner">School owner</option><option value="principal">Principal</option></select></label>
 <label><input type="checkbox" name="self"/> The approver may also approve applications they sent themselves. Tick this if one person does both jobs.</label>
 <button disabled={save.isPending}>Save approver</button><Feedback save={save}/></form>
}

export function Apply({base,props}:{base:string,props?:OfficeProps}){
 const path=base+(props?"/admission-form":"/form")
 const q=useQuery({queryKey:["admissions",props?.actor,path],queryFn:read<FormConfig>(path)})
 const save=useSave()
 const [submitted,setSubmitted]=useState<{ref:string,docs:string[]}>()
 const [key,setKey]=useState(()=>crypto.randomUUID())
 if(!q.data)return <p>{q.error?.message??"Loading form…"}</p>
 const config=q.data
 const entry=submitted?<article><h3>Application recorded</h3><p>Keep this private reference · {submitted.ref}</p>
 {!props&&<Uploads path={base} reference={submitted.ref} labels={submitted.docs}/>}
 <button onClick={()=>{setSubmitted(undefined);setKey(crypto.randomUUID());save.reset()}}>Another application</button></article>:
 <form key={config.version} onChange={()=>setKey(crypto.randomUUID())} onSubmit={e=>{
 e.preventDefault()
 const d=new FormData(e.currentTarget)
 const answers=Object.fromEntries(config.definition.fields.map((f,i)=>[f.label,f.kind==="checkbox"?d.has("f"+i):d.get("f"+i)]))
 save.mutate(async()=>{
 const result=await write<Reference>(base+"/applications",{form_version:config.version,name:d.get("name"),phone:d.get("phone"),consent:d.has("consent"),enquiry_reference:d.get("ref")||null,answers},"POST",key)
 setSubmitted({ref:result.reference,docs:config.definition.documents})
 return "Saved"
 })
 }}>
 <label>Applicant name<input name="name" dir="auto" minLength={2} required/></label>
 <label>Phone<input name="phone" type="tel" required minLength={7}/></label>
 <label>Enquiry reference, if available<input name="ref"/></label>
 {config.definition.fields.map((f,i)=><label key={i}>{f.label}{f.required?" *":""}
 {f.kind==="dropdown"?<select required={f.required} name={"f"+i}><option value="">Select…</option>{f.options?.map(o=><option key={o}>{o}</option>)}</select>:
 <input dir="auto" name={"f"+i} type={f.kind} required={f.required} max={f.kind==="date"&&/birth|\bdob\b/i.test(f.label)?new Date().toLocaleDateString("en-CA"):undefined}/>}</label>)}
 <label><input type="checkbox" name="consent"/> Permission to send a missing-document reminder</label>
 {props&&<p>Review in {config.definition.review_days} days</p>}
 {props&&config.definition.documents.length>0&&<p>Upload after submission · {config.definition.documents.join(", ")}</p>}
 <button disabled={save.isPending}>Submit application</button><Feedback save={save}/></form>
 return <>
 {props?.school.school_permissions?.includes("setup.manage")&&<Configure key={config.version} path={path} config={config}/>}
 {props?props.school.school_permissions?.includes("students.manage")&&<details><summary>Reception application</summary>{entry}</details>:entry}</>
}

export function Placement({sections}:{sections:SectionOption[]}){
 return <><label>Section<select name="section_id" required><option value="">Select destination</option>
 {sections.map(o=><option value={o.id} key={o.id}>{o.label}</option>)}</select></label>
 <label>Roll number<input required name="roll_no" maxLength={32}/></label></>
}
/** The first thing that stops an application from being sent, in the server's own order. */
function blocker(r:Candidate,hasApprover:boolean){
 if(r.missing.length)return "Upload these first: "+r.missing.join(", ")+"."
 if(r.assessment_at&&new Date(r.assessment_at)>new Date())
 return "The assessment is set for "+new Date(r.assessment_at).toLocaleString()+". You can send this after that time. If it has already been held, correct the time above and save."
 if(r.assessment_at&&!r.assessment_note)return "Write the assessment result above and save it first."
 return hasApprover?"":"The school owner or principal must first choose who approves admissions, at the top of Application review."
}
function Review({r,path,sections,hasApprover}:{r:Candidate,path:string,sections:SectionOption[],hasApprover:boolean}){
 const save=useSave()
 const expected_version=r.version
 const blocked=blocker(r,hasApprover)
 const editable=["submitted","returned","rejected","expired"].includes(r.status)
 return <details><summary>{r.name} · {r.status}</summary>
 <p>{r.id} · {r.phone} · Review by {new Date(r.review_at).toLocaleString()}</p>
 {Object.entries(r.answers).map(([k,v])=><p key={k} dir="auto">{k} · {String(v)}</p>)}
 {r.documents.map(d=><p key={d.id}>{d.label} · {d.status} {d.status==="approved"&&<a href={fileUrl(path+"/documents/"+d.id)}>Download</a>}</p>)}
 {r.missing.length>0&&<p>Missing · {r.missing.join(", ")}</p>}
 {editable&&<Uploads path={path} labels={r.missing}/>}
 {r.assessment_at&&<p>Assessment · {new Date(r.assessment_at).toLocaleString()}</p>}
 <p dir="auto">{r.assessment_note}</p>
 {editable&&<><form key={r.assessment_at+"|"+r.assessment_note} onSubmit={e=>{
 e.preventDefault()
 const d=new FormData(e.currentTarget),when=String(d.get("when"))
 save.mutate(async()=>{await write(path+"/assessment",{expected_version,assessment_at:when?new Date(when).toISOString():r.assessment_at,note:d.get("note")},"PUT");return "Assessment saved"})
 }}>
 <label>Schedule or change assessment in local time<input type="datetime-local" name="when"/></label>
 <label>Assessment result or review note<textarea name="note" dir="auto" defaultValue={r.assessment_note??""}/></label>
 <button disabled={save.isPending}>Save assessment</button></form>
 {blocked&&<p id={"blocked-"+r.id}><strong>Not ready to send.</strong> {blocked}</p>}
 <button disabled={save.isPending||!!blocked} aria-describedby={blocked?"blocked-"+r.id:undefined} onClick={()=>save.mutate(async()=>{await write(path+"/review",{expected_version});return "Sent to approver"})}>Send for approval</button></>}
 {r.status==="pending"&&<a href="/approvals">Review in Approvals</a>}
 {r.status==="approved"&&<form onSubmit={e=>{
 e.preventDefault()
 const data=Object.fromEntries(new FormData(e.currentTarget))
 save.mutate(async()=>{await write(path+"/admit",{...data,expected_version});return "Enrolled"})
 }}><label>Admission number<input required name="admission_no"/></label><Placement sections={sections}/>
 <label>Start date<input required type="date" name="starts_on"/></label><button disabled={save.isPending}>Admit and enrol</button></form>}
 <Feedback save={save}/></details>
}
export function ApplicationDesk(props:OfficeProps){
 const [cursor,setCursor]=useState("")
 const base="/schools/"+props.school.school_id
 const path=base+"/applications"
 const q=useQuery({queryKey:["admissions",props.actor,path,cursor],queryFn:read<Applications>(path+(cursor?"?cursor="+cursor:""))})
 const policyPath=base+"/approval-policies"
 const policies=useQuery({queryKey:["approvals","admissions",props.actor,policyPath],queryFn:read<{domain:string,is_active:boolean}[]>(policyPath)})
 // If the rule cannot be read, let the server decide rather than block the button.
 const hasApprover=!policies.data||policies.data.some(p=>p.domain==="admissions"&&p.is_active)
 return <><Apply base={base} props={props}/><details><summary>Application review</summary>
 <button onClick={()=>void q.refetch()}>Refresh decisions</button>
 {!hasApprover&&props.school.school_permissions?.includes("setup.manage")&&<ApproverSetup path={policyPath}/>}
 {q.data?q.data.items.length?q.data.items.map(r=><Review key={r.id} hasApprover={hasApprover} path={path+"/"+r.id} r={r} sections={q.data!.sections}/>):"No applications":q.error?.message??"Loading…"}
 {cursor&&<button onClick={()=>setCursor("")}>First page</button>}{q.data?.next_cursor&&<button onClick={()=>setCursor(q.data?.next_cursor??"")}>Next page</button>}</details></>
}
