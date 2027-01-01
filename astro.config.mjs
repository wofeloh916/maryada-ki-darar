import { defineConfig } from 'astro/config';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT_DIR = path.resolve(__dirname, '..');
const LOCAL_OUTPUTS_DIR = path.join(ROOT_DIR, 'tts_engine', 'outputs');
const LOCAL_SCRIPTS_DIR = path.join(ROOT_DIR, 'tts_engine', 'scripts');
const STATE_JSON_PATH = path.join(ROOT_DIR, 'clanstudio_state.json');

const LOCAL_SPEAKER_LABELS = {
  narrator: ['सूत्रधार', 'Narrator'],
  kavya: ['काव्या', 'Kaavya'],
  tauji: ['ताऊजी', 'Tauji'],
  rajesh: ['राजेश', 'Rajesh'],
  mahendra: ['महेंद्र', 'Mahendra'],
  veeru: ['वीरू', 'Veeru'],
  sunita: ['सुनीता', 'Sunita'],
  balwant: ['बलवंत', 'Balwant'],
  doctor: ['डॉक्टर', 'Doctor'],
  nurse: ['नर्स', 'Nurse'],
  rashmi: ['रश्मि', 'Rashmi'],
  colleague: ['सहकर्मी', 'Colleague'],
  jeweler: ['जौहरी', 'Jeweler'],
  raghunath: ['रघुनाथ काका', 'Raghunath'],
  kamla: ['कमला भाभी', 'Kamla'],
  rekha: ['रेखा', 'Rekha'],
  bablu: ['बबलू', 'Bablu'],
  bujurg: ['बुजुर्ग', 'Elder'],
  sahukar: ['साहूकार', 'Sahukar'],
  postman: ['डाकिया', 'Postman'],
  roommate1: ['रूममेट 1', 'Roommate 1'],
  roommate2: ['रूममेट 2', 'Roommate 2'],
  other: ['अन्य', 'Other'],
};

const POINT_KEEP = {
  laughter: '(हँसी)',
  laughs: '(हँसी)',
  chuckles: '(हल्की हँसी)',
  'small laugh': '(हल्की हँसी)',
  sigh: '(गहरी साँस)',
  sighs: '(गहरी साँस)',
  'soft gasp': '(धीमी सिसकी)',
  gasp: '(सिसकी)',
};

function cleanTranscriptText(raw) {
  return String(raw || '')
    .replace(/<\|speaker:\d+\|>/g, '')
    .replace(/<\/?(?:emphasis|whisper|soft|fast|slow|stress|forceful)>/gi, '')
    .replace(/\[([^\]]+)\]/g, (_, inner) => {
      const k = String(inner).trim().toLowerCase();
      return POINT_KEEP[k] ? ` ${POINT_KEEP[k]} ` : ' ';
    })
    .replace(/\*\*/g, '')
    .replace(/`/g, '')
    .replace(/\s{2,}/g, ' ')
    .trim();
}

function expandTurnRange(tid) {
  const s = String(tid || '');
  if (!s.includes('_')) return [s];
  const [a, b] = s.split('_', 2);
  const ia = parseInt(a, 10);
  const ib = parseInt(b, 10);
  if (Number.isNaN(ia) || Number.isNaN(ib) || ib < ia) return [s];
  const w = Math.max(a.length, b.length);
  const out = [];
  for (let i = ia; i <= ib; i++) out.push(String(i).padStart(w, '0'));
  return out;
}

function buildLocalTranscript(storyKey, adhyayNum) {
  if (!fs.existsSync(LOCAL_OUTPUTS_DIR)) return null;
  let stateChapters = {};
  try {
    if (fs.existsSync(STATE_JSON_PATH)) {
      stateChapters = JSON.parse(fs.readFileSync(STATE_JSON_PATH, 'utf8')).chapters || {};
    }
  } catch {}

  let targetDir = '';
  let bestMtime = -1;
  for (const entry of fs.readdirSync(LOCAL_OUTPUTS_DIR, { withFileTypes: true })) {
    if (!entry.isDirectory()) continue;
    const name = entry.name;
    let sk = '';
    let ad = 0;
    const mSide = /^(ss\d+)_adhyay_(\d+)_/.exec(name);
    const mMain = /^adhyay_(\d+)_/.exec(name);
    if (mSide) { sk = mSide[1]; ad = Number(mSide[2]); }
    else if (mMain) { sk = 'main'; ad = Number(mMain[1]); }
    if (sk !== storyKey || ad !== adhyayNum) continue;
    const full = path.join(LOCAL_OUTPUTS_DIR, name);
    const mp = path.join(full, 'manifest.json');
    if (!fs.existsSync(mp)) continue;
    const mt = fs.statSync(mp).mtimeMs;
    if (mt > bestMtime) { bestMtime = mt; targetDir = full; }
  }
  if (!targetDir) return null;

  const manifest = JSON.parse(fs.readFileSync(path.join(targetDir, 'manifest.json'), 'utf8'));
  const targetDur = Number(manifest.total_duration_s || 0);

  let chapterId = '';
  let titleHi = '';
  for (const [cid, cs] of Object.entries(stateChapters)) {
    if ((cs.story_key || 'main') === storyKey && Number(cs.adhyay) === adhyayNum) {
      chapterId = cid;
      titleHi = cs.title || '';
      break;
    }
  }
  const scriptPath = chapterId ? path.join(LOCAL_SCRIPTS_DIR, `${chapterId}_complete.drama.json`) : '';
  if (!scriptPath || !fs.existsSync(scriptPath)) return null;

  const script = JSON.parse(fs.readFileSync(scriptPath, 'utf8'));
  const turnsById = new Map();
  for (const t of script.turns || []) {
    if (t && t.id) turnsById.set(String(t.id), t);
  }

  const lines = [];
  let tCursor = 0;
  for (const mt of manifest.turns || []) {
    const dur = Number(mt.duration_s || 0);
    const spk = String(mt.speaker || 'narrator').toLowerCase();
    const matched = expandTurnRange(mt.id).map((id) => turnsById.get(id)).filter(Boolean);
    if (!matched.length) { tCursor += dur; continue; }

    const pb = Number(matched[0].pause_before_ms || 0) / 1000;
    const pa = Number(matched[matched.length - 1].pause_after_ms || 0) / 1000;
    const clipStart = tCursor + pb;
    const clipEnd = clipStart + dur;

    const parts = [];
    for (const st of matched) {
      const txt = cleanTranscriptText(st.text);
      if (txt) parts.push([String(st.speaker || spk).toLowerCase(), txt]);
    }
    if (parts.length) {
      const totalChars = parts.reduce((acc, [, txt]) => acc + Math.max(1, txt.length), 0);
      let subCur = clipStart;
      parts.forEach(([pSpk, pTxt], idx) => {
        const share = dur * (Math.max(1, pTxt.length) / totalChars);
        const subEnd = idx === parts.length - 1 ? clipEnd : subCur + share;
        const [labelHi, labelEn] = LOCAL_SPEAKER_LABELS[pSpk] || ['अन्य', 'Other'];
        lines.push({
          s: Math.round(subCur * 100) / 100,
          e: Math.round(subEnd * 100) / 100,
          k: pSpk,
          n: labelHi,
          en: labelEn,
          t: pTxt,
        });
        subCur = subEnd;
      });
    }
    tCursor = clipEnd + pa;
  }

  if (targetDur > 0 && tCursor > 0 && Math.abs(tCursor - targetDur) > 0.5) {
    const ratio = targetDur / tCursor;
    for (const ln of lines) {
      ln.s = Math.round(ln.s * ratio * 100) / 100;
      ln.e = Math.round(ln.e * ratio * 100) / 100;
    }
  }

  return {
    story: storyKey,
    adhyay: adhyayNum,
    title: String(manifest.title || chapterId),
    titleHi,
    lines,
  };
}

function localAudioPlugin() {
  return {
    name: 'local-audio-outputs-server',
    configureServer(server) {
      if (process.env.LOCAL_AUDIO !== '1') return;
      server.middlewares.use('/__local_transcript/', (req, res, next) => {
        if (req.method !== 'GET') return next();
        const raw = (req.url || '').split('?')[0].replace(/^\/+/, '');
        const m = /^([a-z0-9]+)_(\d+)\.json$/i.exec(raw);
        if (!m) {
          res.statusCode = 404;
          res.end('Not found');
          return;
        }
        try {
          const payload = buildLocalTranscript(m[1], Number(m[2]));
          if (!payload) {
            res.statusCode = 404;
            res.end('Transcript not found');
            return;
          }
          res.statusCode = 200;
          res.setHeader('Content-Type', 'application/json; charset=utf-8');
          res.setHeader('Cache-Control', 'no-cache');
          res.end(JSON.stringify(payload));
        } catch (err) {
          res.statusCode = 500;
          res.end(String(err));
        }
      });
      server.middlewares.use('/__local_audio/', (req, res, next) => {
        if (req.method !== 'GET' && req.method !== 'HEAD') return next();
        const rawUrl = (req.url || '').split('?')[0];
        const parts = rawUrl.split('/').filter(Boolean).map((p) => {
          try {
            return decodeURIComponent(p);
          } catch {
            return '';
          }
        });
        if (parts.length !== 2 || !parts[1].toLowerCase().endsWith('.ogg')) {
          res.statusCode = 404;
          res.end('Not found');
          return;
        }
        const target = path.resolve(LOCAL_OUTPUTS_DIR, parts[0], parts[1]);
        if (!target.startsWith(LOCAL_OUTPUTS_DIR + path.sep) || !fs.existsSync(target)) {
          res.statusCode = 404;
          res.end('Audio file not found');
          return;
        }
        const stat = fs.statSync(target);
        const total = stat.size;
        const range = req.headers.range;
        res.setHeader('Content-Type', 'audio/ogg');
        res.setHeader('Accept-Ranges', 'bytes');
        res.setHeader('Cache-Control', 'no-cache');

        if (range) {
          const m = /bytes=(\d*)-(\d*)/.exec(range);
          if (!m) {
            res.statusCode = 416;
            res.setHeader('Content-Range', `bytes */${total}`);
            res.end();
            return;
          }
          const start = m[1] ? parseInt(m[1], 10) : 0;
          const end = m[2] ? Math.min(parseInt(m[2], 10), total - 1) : total - 1;
          if (Number.isNaN(start) || Number.isNaN(end) || start > end || start >= total) {
            res.statusCode = 416;
            res.setHeader('Content-Range', `bytes */${total}`);
            res.end();
            return;
          }
          res.statusCode = 206;
          res.setHeader('Content-Range', `bytes ${start}-${end}/${total}`);
          res.setHeader('Content-Length', String(end - start + 1));
          if (req.method === 'HEAD') {
            res.end();
            return;
          }
          fs.createReadStream(target, { start, end }).pipe(res);
          return;
        }

        res.statusCode = 200;
        res.setHeader('Content-Length', String(total));
        if (req.method === 'HEAD') {
          res.end();
          return;
        }
        fs.createReadStream(target).pipe(res);
      });
    },
  };
}

// Works seamlessly both locally (http://127.0.0.1:4321) and on GitHub Pages
// Set SITE_URL / BASE_PATH env vars in GitHub Actions if hosting under /<repo-name>/
export default defineConfig({
  output: 'static',
  site: process.env.SITE_URL || 'https://wofeloh916.github.io',
  base: process.env.BASE_PATH || '/maryada-ki-darar/',
  build: {
    format: 'directory',
  },
  vite: {
    plugins: [localAudioPlugin()],
  },
});
