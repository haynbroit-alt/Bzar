#!/usr/bin/env python3
import base64,gzip,json,pathlib,subprocess,sys
root=pathlib.Path(__file__).parent/'modules'
files={p.name:base64.b64encode(gzip.compress(p.read_bytes(),9)).decode() for p in sorted(root.glob('*.py'))}
code="""
async () => {
  const files = %s;
  const metadata={main_module:"entry.py",compatibility_date:"2026-01-01",compatibility_flags:["python_workers"]};
  const form=new FormData();
  form.append("metadata",new Blob([JSON.stringify(metadata)],{type:"application/json"}));
  for (const [name,b64] of Object.entries(files)) {
    const bytes=Uint8Array.from(atob(b64),c=>c.charCodeAt(0));
    const text=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
    form.append(name,new Blob([text],{type:"text/x-python"}),name);
  }
  const r=await cloudflare.request({method:"PUT",path:`/accounts/${accountId}/workers/scripts/bzar`,body:form});
  let sub=null;
  try{sub=await cloudflare.request({method:"POST",path:`/accounts/${accountId}/workers/scripts/bzar/subdomain`,body:{enabled:true}});}catch(e){sub={error:String(e)};}
  return {success:r.success,id:r.result?.id,modified:r.result?.modified_on,subdomain:sub?.result||sub};
}
""" % json.dumps(files)
args={"account_id":"b3094220c0b8ed5f46602e3800c8443c","code":code}
out=subprocess.run(['/opt/hatch/bin/cloudflare','execute','--arguments-json',json.dumps(args)],capture_output=True,text=True,timeout=300)
print(out.stdout[:4000]);print(out.stderr[:1000],file=sys.stderr);sys.exit(out.returncode)
