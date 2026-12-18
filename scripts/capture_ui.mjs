// Optional local screenshot smoke test. Start Uvicorn first. Requires Node 22+ and Chrome.
import {spawn} from "node:child_process";
import {mkdtemp, mkdir, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {setTimeout as delay} from "node:timers/promises";
import assert from "node:assert/strict";
const dir=await mkdtemp(join(tmpdir(),"sevaledger-ui-"));
const chrome=spawn(process.env.CHROME_PATH||"C:/Program Files/Google/Chrome/Application/chrome.exe",
  ["--headless","--no-first-run","--disable-background-networking","--disable-extensions",
   "--user-data-dir="+dir,"--remote-debugging-port=0","about:blank"],{windowsHide:true});
let socket;
try{
  const port=await new Promise((resolve,reject)=>{
    chrome.on("error",reject);
    chrome.stderr.on("data",chunk=>{
      const match=String(chunk).match(/DevTools listening on ws:\/\/127\.0\.0\.1:(\d+)/);
      if(match)resolve(match[1]);
    });
    setTimeout(()=>reject(Error("Chrome startup timeout")),15000).unref();
  });
  const tabs=await (await fetch("http://127.0.0.1:"+port+"/json/list")).json();
  socket=new WebSocket(tabs.find(t=>t.type==="page").webSocketDebuggerUrl);
  await new Promise(resolve=>socket.onopen=resolve);
  let id=0;
  const queue=new Map();
  socket.onmessage=({data})=>{
    const msg=JSON.parse(data);
    if(queue.has(msg.id)){queue.get(msg.id)(msg);queue.delete(msg.id)}
  };
  const send=(method,params={})=>new Promise((resolve,reject)=>{
    queue.set(++id,msg=>msg.error?reject(Error(msg.error.message)):resolve(msg.result));
    socket.send(JSON.stringify({id,method,params}));
    setTimeout(()=>reject(Error(method+" timeout")),10000).unref();
  });
  const evaluate=async expression=>{
    const response=await send("Runtime.evaluate",{expression,returnByValue:true});
    if(response.exceptionDetails)throw Error(response.exceptionDetails.text);
    return response.result.value;
  };
  const wait=async expr=>{
    for(let n=0;n<100;n++){
      if(await evaluate(expr))return;
      await delay(100);
    }
    throw Error("UI timeout on "+expr);
  };
  const size=width=>send("Emulation.setDeviceMetricsOverride",{width,height:960,deviceScaleFactor:1,mobile:false});
  const capture=async name=>{
    await delay(350);
    const shot=await send("Page.captureScreenshot",{format:"png",captureBeyondViewport:true});
    await writeFile("docs/"+name+".png",Buffer.from(shot.data,"base64"));
  };
  await mkdir("docs",{recursive:true});
  await size(1440);
  await send("Page.navigate",{url:"http://127.0.0.1:8000/"});
  await wait("document.querySelectorAll('.case').length===4");
  await capture("screening");
  await evaluate("$('#step').click()");
  await wait("records.length===1&&!busy");
  await evaluate("$('#run').click()");
  await wait("records.length===8&&!busy");
  assert.equal(await evaluate("JSON.parse(bundle).run_id.length>0 && !$('#download').hidden"),true);
  await evaluate("document.querySelectorAll('.stage')[6].click();$('#tabs').children[4].click()");
  await wait("$('#content').innerText.includes('புகைப்படம்')");
  await capture("checklist");
  await evaluate("$('#batch').click()");
  await wait("$('#modal').open && $('#rows tbody').rows.length===10");
  await evaluate("$('#close').click()");
  await size(390);
  assert.equal(await evaluate("document.documentElement.scrollWidth<=390"),true);
  console.log("Desktop, mobile width, step, run remaining, Tamil checklist, bundle and batch verified");
  await send("Browser.close");
}finally{
  socket?.close();
  chrome.kill();
}
