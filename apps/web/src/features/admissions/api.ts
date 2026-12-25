import {useMutation, useQueryClient} from "@tanstack/react-query"
import {apiRequest} from "../auth/api"

export function read<T>(path:string){
  return ({signal}:{signal:AbortSignal})=>apiRequest<T>(path,{signal})
}
export function write<T=void>(path:string, body:unknown, method="POST",key=crypto.randomUUID(),headers:Record<string,string>={}){
  return apiRequest<T>(path,{method,body:JSON.stringify(body),headers:{"Idempotency-Key":key,...headers}})
}
export function useSave(){
  const cache=useQueryClient()
  return useMutation({
    mutationFn:(task:()=>Promise<string>)=>task(),
    onSuccess:async()=>{await Promise.all(["admissions","approvals","school"].map(k=>cache.invalidateQueries({queryKey:[k]})))}
  })
}


export const fileUrl=(path:string)=>(import.meta.env.VITE_API_ORIGIN??"")+"/api/v1"+path
export function fileContent(file:File){
 return new Promise<string>((resolve,reject)=>{
 const reader=new FileReader()
 reader.onerror=()=>reject(new Error("Cannot read file"))
 reader.onload=()=>resolve(String(reader.result).split(",")[1])
 reader.readAsDataURL(file)
 })
}
