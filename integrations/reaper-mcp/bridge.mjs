import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {join} from 'node:path';
import {execFileSync} from 'node:child_process';

export const version='0.121.0';

// Only patch fresh copies. Check the exact bridge pair that passed the live trial.
function protectSnapshots(scripts) {
  execFileSync('/usr/bin/patch',['-s','-f','-F','0','-p2'],{
    cwd:scripts,input:fs.readFileSync(new URL('./snapshot-guard.patch',import.meta.url))
  });
  const expected={
    'mcp_bridge.lua':'c8eb4e8030ff2d50b22016e040dea167e87f4c98662d853168830cb3ad911299',
    'mcp_snapshot_lib.lua':'ea75697df62d8a4e020773c670122e97a21a354a286e067ef853d58d8aabf396'
  };
  for (const [file,digest] of Object.entries(expected)) {
    if(createHash('sha256').update(fs.readFileSync(join(scripts,file))).digest('hex')!==digest)
      throw Error('Unexpected REAPER bridge after patching '+file);
  }
}

export function serverPath(install) {
  const pkg=join(install,'node_modules/@mthines/reaper-mcp');
  const spec=JSON.parse(fs.readFileSync(join(pkg,'package.json')));
  if (spec.name!=='@mthines/reaper-mcp'||spec.version!==version)
    throw Error('Expected @mthines/reaper-mcp '+version);
  return pkg;
}

export function stageBridge(pkg,scripts,upstream=false) {
  fs.mkdirSync(scripts,{mode:0o700});
  const source=join(pkg,'reaper');
  for(const f of fs.readdirSync(source).filter(x=>/^mcp_\w+\.lua$/.test(x)))
    fs.copyFileSync(join(source,f),join(scripts,f),fs.constants.COPYFILE_EXCL);
  fs.copyFileSync(join(pkg,'LICENSE'),join(scripts,'LICENSE'));
  if(!upstream) protectSnapshots(scripts);
}

export function serverEnv(resource) {
  return {
    REAPER_RESOURCE_PATH:resource, REAPER_MCP_PROFILE:'project,tracks,media,markers,snapshots',
    REAPER_MCP_TELEMETRY:'0', DO_NOT_TRACK:'1', REAPER_MCP_UPDATE_CHECK:'0', OTEL_SDK_DISABLED:'true'
  };
}

export function checkResource(resource) {
  if(!fs.existsSync(join(resource,'reaper.ini'))) throw Error('Choose an initialized REAPER resource folder.');
  for(const file of ['Scripts/mcp_bridge.lua','Scripts/reaper-mcp/MCP Bridge/mcp_bridge.lua'])
    if(fs.existsSync(join(resource,file))) throw Error('Existing bridge detected. Keep the existing installation separate.');
}
