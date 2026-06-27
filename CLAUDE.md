# CLAUDE.md — score-emotion-player

PDF 樂譜 → 讀譜(OMR)→ 依情緒做**情感演奏** → MP3/MIDI。本機 CLI 工具。

> **新接手者(任何 AI/人)先讀 [`ARCHITECTURE.md`](ARCHITECTURE.md)** —— 引擎中立的完整系統參考:
> 架構、資料流、檔案地圖、關鍵決策與理由、環境坑、研究依據、路線圖。
> 本檔(CLAUDE.md)= 規則 + 怎麼跑;`PROGRESS.md` = 時序里程碑日誌。

## How to run
```bash
cd ~/Desktop/AI_MAC/Projects/score-emotion-player
# 從乾淨 MusicXML（跳過 OMR，最快驗收情感引擎）
python3 play.py samples/demo.musicxml --from-musicxml --emotion sad
# 從 PDF（走 OMR）
python3 play.py path/to/score.pdf --emotion happy
# 從圖片（png/jpg/jpeg/tif/bmp/webp/gif/ppm/pgm）；多張 = 多頁，依序合併
python3 play.py page1.png page2.png --emotion tender
python3 play.py photo.jpg --scanned --emotion calm   # 手機拍照/掃描走預處理
python3 play.py --list-emotions
```
輸入格式由 `ingest.py` 的 `IMAGE_EXTS`/`SYMBOLIC_EXTS` 集中定義。圖片一律先經
`normalize_image()`（攤平透明/動畫 → 白底 RGB PNG）再進 oemer。
輸出在 `out/`：`<name>_<emotion>.mp3` + `.mid` + 中間 `.musicxml`。

## Architecture (pipeline)
`ingest.py` (PDF→MusicXML, oemer) → `score_model.py` (music21 → 內部 Score) →
`emotion.py` (情緒/V-A → ExpressionParams) → `performance.py` (KTH 規則 → 每音 onset/dur/vel)
→ `render.py` (→MIDI →WAV via synth.py →MP3 via ffmpeg)。`config.py` 集中路徑。

## Hard rules / environment gotchas
- **無 venv**：本機缺 `python3-venv` 且需 sudo。套件裝在 user site
  (`pip install --user --break-system-packages`)。
- **無系統 fluidsynth、無 sudo**：合成走 `src/synth.py`，借用 pygame 內含的
  `libfluidsynth.so`（RTLD_GLOBAL 預載 + monkeypatch find_library）。勿改成需要 apt 的方案。
- **CPU 無 AVX2、無 GPU**：情感層用**規則式**（KTH / Bresin-Friberg），不要引入
  深度學習演奏模型（VirtuosoNet 等）。oemer 的 onnxruntime 能跑但**慢**。
- **重用既有資產**：SoundFont 與 ffmpeg 走 `config.py` 的路徑，勿另抓。
- 所有 MusicXML/MIDI I/O 一律用 music21 / mido / partitura，不手刻 parser。

## Expressive engine grounding
情感→演奏參數對應出自 **KTH rule system / Director Musices** 與
**Bresin & Friberg "seven musical variables"**（tempo, sound level, articulation,
phrasing, register, timbre, attack）落在 **Russell Valence–Arousal** 平面。數值範圍在
`emotion.py` 內以註解標註來源。驗收看**統計差異**（同曲不同情緒，tempo/力度/圓滑度可量測地不同），不是主觀感覺。

工作紀律見 `PROGRESS.md`（單一錨點，每個里程碑更新；偏題用 timebox + parking lot）。
