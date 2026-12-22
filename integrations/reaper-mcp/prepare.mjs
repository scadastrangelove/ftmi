import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {parseArgs} from 'node:util';
import {fileURLToPath} from 'node:url';
import {checkResource,serverPath,stageBridge} from './bridge.mjs';

const {values:{install,out,resource}}=parseArgs({options:{
  install:{type:'string'},out:{type:'string'},resource:{type:'string'}
}});
if(!install||!out||process.platform!=='darwin')
  throw Error('On macOS use --install PRIVATE_PREFIX --out NEW_FOLDER [--resource REAPER_RESOURCE_DIR]');
const profile=fs.realpathSync(resource||path.join(os.homedir(),'Library/Application Support/REAPER'));
checkResource(profile);
const prefix=fs.realpathSync(install);
const destination=path.resolve(out);
const pkg=serverPath(prefix);
if(fs.existsSync(path.join(profile,'Scripts/mcp_bridge_data/heartbeat.json')))
  throw Error('Check the existing bridge heartbeat before installing another bridge.');
stageBridge(pkg,destination);
const config={mcpServers:{'ftmi-reaper':{
  type:'stdio',command:process.execPath,args:[fileURLToPath(new URL('./serve.mjs',import.meta.url)),prefix,profile]
}}};
const file=path.join(destination,'mcp.example.json');
fs.writeFileSync(file,JSON.stringify(config,null,2)+'\n',{flag:'wx',mode:0o600});
console.log('Prepared only. No actions loaded and no configuration changed.');
console.log(path.join(destination,'mcp_bridge.lua'));
console.log(file);
