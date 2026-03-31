import "./style.css";

type Voice = {
  id: string;
  label: string;
  hint: string;
  downloaded: boolean;
};

function escapeHtml(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/"/g, "&quot;");
}

async function apiErrorMessage(r: Response): Promise<string> {
  const raw = await r.text();
  try {
    const j = JSON.parse(raw) as { detail?: unknown };
    if (j.detail != null) {
      if (typeof j.detail === "string") return j.detail;
      if (Array.isArray(j.detail))
        return j.detail.map((x) => JSON.stringify(x)).join("; ");
      return JSON.stringify(j.detail);
    }
  } catch {
    /* use raw */
  }
  const tail = raw.length > 600 ? `${raw.slice(0, 600)}…` : raw;
  return tail || `HTTP ${r.status}`;
}

const app = document.querySelector<HTMLDivElement>("#app")!;

app.innerHTML = `
  <h1>Piper 离线 TTS</h1>
  <p class="sub">选择音色后，首次使用会从 Hugging Face 下载 ONNX（约几十 MB）。已下载的文件在后端的 <code>server/voices_cache/</code>，不会重复下载（需先在本仓库另开终端启动 API，见 README）。</p>
  <p class="callout" id="lang-callout" aria-live="polite"></p>

  <div class="field">
    <label for="voice">音色</label>
    <select id="voice"></select>
    <p class="hint" id="voice-hint"></p>
  </div>

  <div class="field">
    <label for="text">文本</label>
    <textarea id="text" placeholder="输入要朗读的文字…"></textarea>
  </div>

  <div class="row">
    <button type="button" id="btn-prefetch">仅下载此音色</button>
    <button type="button" id="btn-speak">生成并播放</button>
  </div>
  <p class="status" id="status" aria-live="polite"></p>
  <audio id="player" controls></audio>
`;

const elVoice = document.querySelector<HTMLSelectElement>("#voice")!;
const elVoiceHint = document.querySelector<HTMLElement>("#voice-hint")!;
const elText = document.querySelector<HTMLTextAreaElement>("#text")!;
const elStatus = document.querySelector<HTMLElement>("#status")!;
const elPlayer = document.querySelector<HTMLAudioElement>("#player")!;
const btnPrefetch = document.querySelector<HTMLButtonElement>("#btn-prefetch")!;
const btnSpeak = document.querySelector<HTMLButtonElement>("#btn-speak")!;
const elLangCallout = document.querySelector<HTMLElement>("#lang-callout")!;

elText.value = "大家好，这是 Piper 离线语音。Hello from Piper.";

let voiceListCache: Voice[] = [];

function hasCJK(s: string): boolean {
  return /[\u3400-\u9FFF]/.test(s);
}

function hasLatinWord(s: string): boolean {
  return /[a-zA-Z]{2,}/.test(s);
}

function isZhVoiceId(id: string): boolean {
  return id.startsWith("zh_");
}

function isEnVoiceId(id: string): boolean {
  return id.startsWith("en_");
}

/** Piper 每个 ONNX 基本只服务一种「主语言」音素体系，不能像大模型那样自然中英一条流混读。 */
function updateLangCallout() {
  const t = elText.value;
  const id = elVoice.value;
  if (!hasCJK(t) || !hasLatinWord(t)) {
    elLangCallout.textContent = "";
    return;
  }
  if (isZhVoiceId(id)) {
    elLangCallout.textContent =
      "中英混在同一句话里：当前是中文音色，英文会按中文音素规则硬念，容易怪或听不清，这是 Piper 单模型的正常限制。要两种语言都自然，需分段用中/英音色各生成再拼接，或换支持混读的大模型 TTS。";
    return;
  }
  if (isEnVoiceId(id)) {
    elLangCallout.textContent =
      "中英混在同一句话里：当前是英文音色，中文通常无法正确音素化，会读坏或跳过。请删掉中文或改用中文音色只念中文。";
    return;
  }
  elLangCallout.textContent = "";
}

function setStatus(msg: string, kind: "" | "warn" | "err" = "") {
  elStatus.textContent = msg;
  elStatus.className = "status" + (kind ? ` ${kind}` : "");
}

function voiceOptionLabel(v: Voice): string {
  const tag = v.downloaded ? "已下载" : "未下载";
  return `${v.label} · ${tag}`;
}

function populateSelect() {
  const selected = elVoice.value;
  elVoice.innerHTML = voiceListCache
    .map(
      (v) =>
        `<option value="${v.id.replace(/"/g, "&quot;")}">${escapeHtml(voiceOptionLabel(v))}</option>`,
    )
    .join("");
  if (selected && voiceListCache.some((v) => v.id === selected)) {
    elVoice.value = selected;
  }
}

function currentVoice(): Voice | undefined {
  return voiceListCache.find((v) => v.id === elVoice.value);
}

function updateHint() {
  const v = currentVoice();
  elVoiceHint.textContent = v ? (v.hint ? `${v.hint} ` : "") + (v.downloaded ? "" : "（尚未下载，朗读时会自动拉取）") : "";
  updateLangCallout();
}

elVoice.addEventListener("change", () => {
  updateHint();
});

elText.addEventListener("input", () => {
  updateLangCallout();
});

async function refreshVoicesFromServer() {
  const r = await fetch("/api/voices");
  if (!r.ok) throw new Error(await apiErrorMessage(r));
  const data = (await r.json()) as { voices: Voice[] };
  voiceListCache = data.voices;
  populateSelect();
  updateHint();
}

async function loadVoices() {
  setStatus("正在加载音色列表…");
  await refreshVoicesFromServer();
  setStatus("已就绪。未下载的音色可在朗读或「仅下载」时拉取。");
}

async function prefetch() {
  const voiceId = elVoice.value;
  btnPrefetch.disabled = true;
  btnSpeak.disabled = true;
  setStatus("正在确保音色文件已就绪（若未下载会从网络拉取，可能较久）…", "warn");
  try {
    const r = await fetch("/api/prefetch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ voice_id: voiceId }),
    });
    if (!r.ok) {
      throw new Error(await apiErrorMessage(r));
    }
    const j = (await r.json()) as { already_cached: boolean };
    await refreshVoicesFromServer();
    setStatus(
      j.already_cached ? "此音色已在本地，无需重复下载。" : "下载完成，已写入 server/voices_cache。",
    );
  } catch (e) {
    setStatus(e instanceof Error ? e.message : String(e), "err");
  } finally {
    btnPrefetch.disabled = false;
    btnSpeak.disabled = false;
  }
}

async function speak() {
  const voiceId = elVoice.value;
  const text = elText.value.trim();
  if (!text) {
    setStatus("请先输入文本。", "warn");
    return;
  }
  btnPrefetch.disabled = true;
  btnSpeak.disabled = true;
  setStatus("正在准备音色并合成（首次含时请稍候）…", "warn");
  elPlayer.removeAttribute("src");
  try {
    const r = await fetch("/api/speak", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ voice_id: voiceId, text }),
    });
    if (!r.ok) {
      throw new Error(await apiErrorMessage(r));
    }
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const prev = elPlayer.src;
    if (prev.startsWith("blob:")) URL.revokeObjectURL(prev);
    elPlayer.src = url;
    await elPlayer.play();
    await refreshVoicesFromServer();
    setStatus("合成完成，正在播放。");
  } catch (e) {
    setStatus(e instanceof Error ? e.message : String(e), "err");
  } finally {
    btnPrefetch.disabled = false;
    btnSpeak.disabled = false;
  }
}

btnPrefetch.addEventListener("click", () => void prefetch());
btnSpeak.addEventListener("click", () => void speak());

void loadVoices().catch((e) => setStatus(e instanceof Error ? e.message : String(e), "err"));
