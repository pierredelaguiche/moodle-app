import { html, Icon, useStore } from '../lib.js';
import { Nav } from './nav.js';
import { Activity } from './activity.js';

function SyncBox() {
  const b = useStore('badges');
  const when = !b ? '…' : b.syncing ? 'Checking Moodle…' : b.signed_out ? 'Moodle signed you out' : b.scan_error ? 'Last check failed: ' + b.scan_error : b.scanned_at ? 'Checked ' + ago(b.scanned_at) : 'Not checked yet';
  return html`<div class=${'sync' + (b && b.syncing ? ' busy' : '') + (b && b.scan_error ? ' err' : '')}>
    <button id="sync" class="primary" title="Ask Moodle what is new (Shift R)" onClick=${checkMoodle}><${Icon} name="refresh" /><span class="t">Check Moodle</span></button>
    ${b && b.signed_out && !b.syncing ? html`<button id="signin" title="Moodle no longer accepts the saved sign-in" onClick=${signIn}>Sign in again</button>` : null}
    <span class="when" id="syncwhen">${when}</span>
  </div>`;
}

function Sidebar() {
  return html`
    <div class="brand"><span class="logo">S</span><span class="t">Studyhall</span></div>
    <${Nav} />
    <div class="sp"></div>
    <${Activity} />
    <${SyncBox} />
    <button class="navitem" id="palbtn" title="Jump to a page or file" onClick=${openPalette}><${Icon} name="search" /><span class="t">Search and jump</span><kbd>⌘K</kbd></button>
    <button class="navitem" id="helpbtn" title="Quick start, how to use each page, keyboard and mouse" onClick=${() => help()}><${Icon} name="help" /><span class="t">Help</span></button>
    <button class="navitem" id="more" title="More" onClick=${moreMenu}><${Icon} name="more" /><span class="t">More</span></button>`;
}

App.ui.Sidebar = Sidebar;
