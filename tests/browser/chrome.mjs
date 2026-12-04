// Headless Chrome for one browser test script. However the script ends (normally, with an error, or on Ctrl-C or a
// kill signal), Chrome and every process it started are stopped and its throwaway profile folder is removed: each
// profile is tens of megabytes, and a Chrome left running keeps its memory and port. Only a script killed outright
// (SIGKILL, such as a test's timeout) skips this; the pytest side (conftest.py) cleans up after that.
import { spawn, spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const CHROME = process.env.CHROME || [
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome', '/usr/bin/chromium',
  'C:/Program Files/Google/Chrome/Application/chrome.exe'].find(existsSync);
const sleep = ms => new Promise(r => setTimeout(r, ms));

// Starts Chrome with DevTools on `port`, plus `args` (such as the window size), and returns its first page's DevTools
// target. Without Chrome, the script prints SKIP and ends.
export async function launchChrome(port, args) {
  if (!CHROME) { console.log('SKIP no Chrome'); process.exit(0); }
  // LAE_CHROME_PROFILES: set by conftest.py, so its own cleanup finds a profile this script couldn't remove.
  const profile = mkdtempSync(join(process.env.LAE_CHROME_PROFILES || tmpdir(), 'lae-chrome-'));
  const flags = ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--no-first-run',
    '--no-default-browser-check', ...(process.platform === 'linux' ? ['--no-sandbox'] : []), ...args, 'about:blank'];
  // On Linux and macOS Chrome gets a process group of its own, so stopping the group stops its helper processes too.
  let chrome, exited = false;
  const start = () => {
    exited = false;
    chrome = spawn(CHROME, flags, { stdio: 'ignore', detached: process.platform !== 'win32' });
    chrome.on('exit', () => { exited = true; });
  };
  start();
  let cleaned = false;
  const cleanUp = () => {
    if (cleaned) return;
    cleaned = true;
    if (process.platform === 'win32') spawnSync('taskkill', ['/pid', String(chrome.pid), '/t', '/f'], { stdio: 'ignore' });
    else try { process.kill(-chrome.pid, 'SIGKILL'); } catch { /* the group already ended */ }
    // Chrome's files can stay locked for a moment after it is killed.
    rmSync(profile, { recursive: true, force: true, maxRetries: 20, retryDelay: 100 });
  };
  process.on('exit', cleanUp);  // also runs after an uncaught error
  for (const signal of ['SIGINT', 'SIGTERM', 'SIGHUP']) process.on(signal, () => process.exit(1));
  // A busy Windows CI machine can take most of a minute to start Chrome, and a Chrome that quits at once (its port
  // still held by one just stopped) is started again once rather than waited on.
  let restarted = false;
  for (let i = 0; i < 600; i++) {
    try {
      const debugPort = port || Number(readFileSync(join(profile, 'DevToolsActivePort'), 'utf8').split('\n')[0]);
      const target = (await (await fetch(`http://127.0.0.1:${debugPort}/json/list`)).json()).find(t => t.type === 'page');
      if (target) return target;
    } catch { /* not listening yet */ }
    if (exited && !restarted) { restarted = true; await sleep(1000); start(); }
    await sleep(100);
  }
  throw new Error(`Chrome didn't open DevTools on port ${port} within 60 seconds${exited ? ' (it quit twice)' : ''}.`);
}
