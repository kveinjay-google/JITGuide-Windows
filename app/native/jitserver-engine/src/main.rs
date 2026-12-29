#![allow(dead_code)]
mod device;
mod scripts;
use std::io::{self,BufRead,Write};
use std::sync::{Arc,atomic::{AtomicBool,Ordering}};
fn main(){
    let mut line=String::new();if io::stdin().read_line(&mut line).is_err(){return;}
    let request:serde_json::Value=match serde_json::from_str(&line){Ok(v)=>v,Err(_)=>{println!("{{\"ok\":false,\"error\":\"invalid request\"}}");return;}};
    let cancelled=Arc::new(AtomicBool::new(false));let flag=Arc::clone(&cancelled);
    std::thread::spawn(move||{let mut s=String::new();let _=io::stdin().lock().read_line(&mut s);flag.store(true,Ordering::SeqCst);});
    let runtime=tokio::runtime::Runtime::new().unwrap();
    let result=runtime.block_on(async{tokio::time::timeout(std::time::Duration::from_secs(600),device::guide_request(&request,cancelled)).await});
    let output=match result {Ok(Ok(data))=>serde_json::json!({"ok":true,"data":data}),Ok(Err(error))=>serde_json::json!({"ok":false,"error":format!("{error:#}")}),Err(_)=>serde_json::json!({"ok":false,"error":"operation timed out"})};
    println!("{output}");let _=io::stdout().flush();runtime.shutdown_timeout(std::time::Duration::from_secs(2));
}
