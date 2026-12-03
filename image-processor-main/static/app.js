/**
 * DSP IMAGE STUDIO - CLIENT-SIDE APPLICATION JAVASCRIPT
 */

// ================= APP STATE =================
const state = {
  originalURL: null,     // Ảnh gốc ban đầu
  currentURL: null,      // Ảnh làm việc hiện tại (dùng để gửi lên API)
  processedURL: null,    // Ảnh kết quả mới nhất vừa xử lý
  originalBlob: null,    // Cache Blob của ảnh gốc
  currentBlob: null,     // Cache Blob của ảnh làm việc hiện tại
  history: [],           // Stack lịch sử để Hoàn tác (Undo)
  redoStack: [],         // Stack để Làm lại (Redo)
  activeView: 'side',    // 'side', 'split', 'result', 'original'
  histogramData: null,   // Dữ liệu lược đồ { gray, r, g, b }
  originalHistogramData: null, // Lưu histogram ảnh ban đầu
  activeHistChannel: 'gray',
  detectedSkewAngle: 0,
};

function setProcStatus(text, type = 'normal') {
  const status = document.getElementById('procStatus');
  if (!status) return;
  status.textContent = text;
  if (type === 'loading') {
    status.style.color = '#38bdf8';
  } else if (type === 'success') {
    status.style.color = '#10b981';
    setTimeout(() => {
      if (status.textContent === text) status.textContent = '';
    }, 2500);
  } else if (type === 'error') {
    status.style.color = '#f87171';
  } else {
    status.style.color = 'var(--accent)';
  }
}

// ================= DOM ELEMENTS =================
const fileInput = document.getElementById('fileInput');
const emptyState = document.getElementById('emptyState');
const viewport = document.getElementById('viewport');
const imageInfoBadge = document.getElementById('imageInfoBadge');
const infoDims = document.getElementById('infoDims');
const infoRatio = document.getElementById('infoRatio');
const infoBrightness = document.getElementById('infoBrightness');

const origImg = document.getElementById('origImg');
const procImg = document.getElementById('procImg');
const singleImg = document.getElementById('singleImg');
const splitOrigImg = document.getElementById('splitOrigImg');
const splitProcImg = document.getElementById('splitProcImg');
const splitAfterBox = document.getElementById('splitAfterBox');
const splitDivider = document.getElementById('splitDivider');
const splitWrapper = document.getElementById('splitWrapper');

const viewSide = document.getElementById('viewSide');
const viewSplit = document.getElementById('viewSplit');
const viewSingle = document.getElementById('viewSingle');

const histCard = document.getElementById('histCard');
const histCanvas = document.getElementById('histCanvas');

const btnApply = document.getElementById('btnApply');
const btnUndo = document.getElementById('btnUndo');
const btnRedo = document.getElementById('btnRedo');
const btnReset = document.getElementById('btnReset');
const downloadBtn = document.getElementById('downloadBtn');

// ================= SLIDER VALUE BINDINGS =================
function bindSlider(sliderId, displayId, suffix = '') {
  const slider = document.getElementById(sliderId);
  const display = document.getElementById(displayId);
  if (!slider || !display) return;
  const update = () => {
    display.textContent = slider.value + suffix;
    if (sliderId.startsWith('enh-')) {
      if (typeof triggerLiveEnhance === 'function') triggerLiveEnhance();
    } else if (sliderId.startsWith('flt-')) {
      if (typeof triggerLiveFilter === 'function') triggerLiveFilter();
    } else if (sliderId.startsWith('trans-')) {
      if (typeof triggerLiveTransform === 'function') triggerLiveTransform();
    }
  };
  slider.addEventListener('input', update);
  slider.addEventListener('change', update);
  display.textContent = slider.value + suffix;
}

// Enhance sliders
bindSlider('enh-brightness', 'v-enh-bri');
bindSlider('enh-contrast', 'v-enh-con');
bindSlider('enh-gamma', 'v-enh-gam');
bindSlider('enh-clahe', 'v-enh-clahe');
bindSlider('enh-saturation', 'v-enh-sat');
bindSlider('enh-hue', 'v-enh-hue', '°');
bindSlider('enh-temp', 'v-enh-temp');
bindSlider('enh-tint', 'v-enh-tint');
bindSlider('enh-denoise', 'v-enh-denoise');
bindSlider('enh-sharpen', 'v-enh-sharp');
bindSlider('enh-upscale', 'v-enh-up', 'x');

// Filter sliders
bindSlider('flt-ksize', 'v-flt-ksize');
bindSlider('flt-sigma', 'v-flt-sigma');
bindSlider('flt-canny-th1', 'v-canny-th1');
bindSlider('flt-canny-th2', 'v-canny-th2');
bindSlider('flt-binth', 'v-flt-binth');
bindSlider('flt-fft-cutoff', 'v-fft-cutoff');
bindSlider('flt-fft-order', 'v-fft-order');

// Transform sliders
bindSlider('trans-rot', 'v-trans-rot', '°');
bindSlider('trans-tx', 'v-trans-tx', 'px');
bindSlider('trans-ty', 'v-trans-ty', 'px');
bindSlider('trans-shx', 'v-trans-shx');
bindSlider('trans-scale', 'v-trans-scale', '%');

// Segment sliders
bindSlider('seg-bs', 'v-seg-bs');
bindSlider('seg-C', 'v-seg-C');
bindSlider('seg-minarea', 'v-seg-minarea', ' px²');
bindSlider('seg-smin', 'v-seg-smin');

// Hue dual range
const segHmin = document.getElementById('seg-hmin');
const segHmax = document.getElementById('seg-hmax');
const vSegHue = document.getElementById('v-seg-hue');
function updateHueDisplay() {
  if (segHmin && segHmax && vSegHue) {
    vSegHue.textContent = `${segHmin.value} - ${segHmax.value}`;
  }
}
if (segHmin && segHmax) {
  segHmin.addEventListener('input', updateHueDisplay);
  segHmax.addEventListener('input', updateHueDisplay);
}

// ================= TAB NAVIGATION =================
document.querySelectorAll('.tool-tab').forEach(tab => {
  tab.addEventListener('click', () => {
    document.querySelectorAll('.tool-tab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.tool-panel').forEach(p => p.classList.remove('active'));
    tab.classList.add('active');
    const panelId = 'tab-' + tab.dataset.tab;
    const panel = document.getElementById(panelId);
    if (panel) panel.classList.add('active');
  });
});

// ================= DROPDOWN TOGGLES =================
document.querySelectorAll('.dropdown').forEach(dd => {
  const btn = dd.querySelector('button');
  if (!btn) return;
  btn.addEventListener('click', (e) => {
    e.stopPropagation();
    document.querySelectorAll('.dropdown').forEach(d => { if (d !== dd) d.classList.remove('active'); });
    dd.classList.toggle('active');
  });
});
document.addEventListener('click', () => {
  document.querySelectorAll('.dropdown').forEach(dd => dd.classList.remove('active'));
});

// ================= VIEW MODES & SPLIT SLIDER =================
document.querySelectorAll('.view-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.view-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    setViewMode(btn.dataset.view);
  });
});

function setViewMode(mode) {
  state.activeView = mode;
  if (!state.currentURL) return;

  viewSide.style.display = 'none';
  viewSplit.style.display = 'none';
  viewSingle.style.display = 'none';

  if (mode === 'side') {
    viewSide.style.display = 'grid';
  } else if (mode === 'split') {
    viewSplit.style.display = 'flex';
    initSplitSlider();
  } else if (mode === 'result') {
    viewSingle.style.display = 'flex';
    singleImg.src = state.processedURL || state.currentURL;
  } else if (mode === 'original') {
    viewSingle.style.display = 'flex';
    singleImg.src = state.originalURL;
  }
}

// Split slider drag handling
let isDraggingSplit = false;
function initSplitSlider() {
  if (!splitWrapper) return;
  const setPosition = (clientX) => {
    const rect = splitWrapper.getBoundingClientRect();
    let x = clientX - rect.left;
    x = Math.max(0, Math.min(x, rect.width));
    const pct = (x / rect.width) * 100;
    splitAfterBox.style.width = pct + '%';
    splitDivider.style.left = pct + '%';
  };

  splitDivider.onmousedown = (e) => {
    e.preventDefault();
    isDraggingSplit = true;
  };
  window.onmousemove = (e) => {
    if (!isDraggingSplit) return;
    setPosition(e.clientX);
  };
  window.onmouseup = () => { isDraggingSplit = false; };
}

// ================= FILE LOADING & STATE INITIALIZATION =================
fileInput.addEventListener('change', (e) => {
  const file = e.target.files[0];
  if (file) loadImageFromFile(file);
});

// Drag and drop into viewport
viewport.addEventListener('dragover', (e) => {
  e.preventDefault();
  emptyState.classList.add('drag-over');
});
viewport.addEventListener('dragleave', () => {
  emptyState.classList.remove('drag-over');
});
viewport.addEventListener('drop', (e) => {
  e.preventDefault();
  emptyState.classList.remove('drag-over');
  if (e.dataTransfer.files && e.dataTransfer.files[0]) {
    loadImageFromFile(e.dataTransfer.files[0]);
  }
});

// Paste from clipboard (Ctrl + V)
window.addEventListener('paste', (e) => {
  const items = e.clipboardData?.items;
  if (!items) return;
  for (let i = 0; i < items.length; i++) {
    if (items[i].type.indexOf('image') !== -1) {
      const file = items[i].getAsFile();
      if (file) loadImageFromFile(file);
      break;
    }
  }
});

// Sample images click
document.querySelectorAll('[data-sample]').forEach(link => {
  link.addEventListener('click', async (e) => {
    e.preventDefault();
    const url = link.dataset.sample;
    const coinMode = link.dataset.coinMode || '';
    const coinCurrency = link.dataset.coinCurrency || '';
    try {
      const res = await fetch(url);
      const blob = await res.blob();
      await loadImageFromFile(blob);
      if (coinMode) {
        activateToolTab('coins');
        const clsEl = document.getElementById('coinClassifyMode');
        if (clsEl) {
          clsEl.value = coinMode;
          clsEl.dispatchEvent(new Event('change', { bubbles: false }));
        }
        if (coinCurrency) {
          const curEl = document.getElementById('coinCurrencyPreset');
          if (curEl) {
            curEl.value = coinCurrency;
            curEl.dispatchEvent(new Event('change', { bubbles: false }));
          }
        }
        await runCoinAnalysis();
      }
    } catch (err) {
      alert('Không tải được ảnh mẫu: ' + err.message);
    }
  });
});

function loadImageFromFile(fileBlob) {
  return new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = async (e) => {
      const dataURL = e.target.result;
      state.originalURL = dataURL;
      state.currentURL = dataURL;
      state.processedURL = dataURL;
      state.originalBlob = fileBlob;
      state.currentBlob = fileBlob;
      state.history = [];
      state.redoStack = [];

      // Cập nhật giao diện
      emptyState.style.display = 'none';
      histCard.style.display = 'block';
      imageInfoBadge.style.display = 'inline-flex';
      btnApply.disabled = false;
      btnReset.disabled = false;
      downloadBtn.disabled = false;
      btnUndo.disabled = true;
      btnRedo.disabled = true;

      updateImageViews(dataURL, dataURL);
      setViewMode(state.activeView);
      resetEnhanceSlidersSilent();

      // Lấy metadata và histogram ban đầu từ backend
      await fetchImageInfo(fileBlob);
      resolve();
    };
    reader.readAsDataURL(fileBlob);
  });
}

function updateImageViews(origSrc, procSrc) {
  origImg.src = origSrc;
  procImg.src = procSrc;
  singleImg.src = procSrc;
  splitOrigImg.src = origSrc;
  splitProcImg.src = procSrc;
}

// ================= API FETCH HELPER =================
function dataURLtoBlob(dataURL) {
  const [header, data] = dataURL.split(',');
  const mime = header.match(/:(.*?);/)[1];
  const bin = atob(data);
  const arr = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
  return new Blob([arr], { type: mime });
}

async function callAPI(endpoint, params, button) {
  if (!state.currentURL) {
    alert('Vui lòng chọn hoặc tải ảnh lên trước!');
    return null;
  }
  const originalText = button ? button.textContent : '';
  if (button) {
    button.disabled = true;
    button.textContent = 'Đang xử lý...';
  }

  try {
    const blob = state.currentBlob || dataURLtoBlob(state.currentURL);
    const fd = new FormData();
    fd.append('file', blob, 'image.png');
    for (const [k, v] of Object.entries(params)) {
      fd.append(k, typeof v === 'boolean' ? (v ? 1 : 0) : v);
    }

    const res = await fetch(endpoint, { method: 'POST', body: fd });
    if (!res.ok) {
      const errText = await res.text();
      alert('Lỗi xử lý: ' + errText);
      return null;
    }
    return await res.json();
  } catch (err) {
    alert('Lỗi kết nối máy chủ: ' + err.message);
    return null;
  } finally {
    if (button) {
      button.disabled = false;
      button.textContent = originalText;
    }
  }
}

async function fetchImageInfo(fileBlob) {
  try {
    const fd = new FormData();
    fd.append('file', fileBlob, 'image.png');
    const res = await fetch('/api/info', { method: 'POST', body: fd });
    if (res.ok) {
      const data = await res.json();
      infoDims.textContent = `${data.width} × ${data.height} px`;
      infoRatio.textContent = `Tỉ lệ ${data.aspect_ratio}`;
      infoBrightness.textContent = `Độ sáng TB: ${data.mean_brightness}`;

      // Điền sẵn kích thước cho khung crop
      document.getElementById('cropW').value = data.width;
      document.getElementById('cropH').value = data.height;

      state.histogramData = data.histogram;
      state.originalHistogramData = data.histogram;
      drawHistogram();
    }
  } catch (err) {
    console.warn('Lỗi tải thông tin ảnh:', err);
  }
}

// ================= CONTINUOUS EDITING PIPELINE (APPLY, UNDO, REDO, RESET) =================
btnApply.addEventListener('click', () => {
  if (!state.processedURL || state.processedURL === state.currentURL) return;

  // Lưu lại vào stack hoàn tác
  state.history.push({ url: state.currentURL, blob: state.currentBlob });
  state.redoStack = [];
  btnUndo.disabled = false;
  btnRedo.disabled = true;

  // Áp dụng kết quả thành ảnh làm việc hiện tại
  state.currentURL = state.processedURL;
  state.currentBlob = dataURLtoBlob(state.processedURL);
  updateImageViews(state.currentURL, state.processedURL);
  resetEnhanceSlidersSilent();

  setProcStatus('✓ Đã áp dụng làm ảnh đang sửa', 'success');
});

btnUndo.addEventListener('click', () => {
  if (state.history.length === 0) return;
  state.redoStack.push({ url: state.currentURL, blob: state.currentBlob });
  const prev = state.history.pop();
  state.currentURL = prev.url;
  state.currentBlob = prev.blob;
  state.processedURL = prev.url;
  updateImageViews(state.currentURL, state.processedURL);
  resetEnhanceSlidersSilent();
  btnUndo.disabled = (state.history.length === 0);
  btnRedo.disabled = false;
  setProcStatus('↩️ Đã hoàn tác', 'success');
});

btnRedo.addEventListener('click', () => {
  if (state.redoStack.length === 0) return;
  state.history.push({ url: state.currentURL, blob: state.currentBlob });
  const next = state.redoStack.pop();
  state.currentURL = next.url;
  state.currentBlob = next.blob;
  state.processedURL = next.url;
  updateImageViews(state.currentURL, state.processedURL);
  resetEnhanceSlidersSilent();
  btnUndo.disabled = false;
  btnRedo.disabled = (state.redoStack.length === 0);
  setProcStatus('↪️ Đã làm lại', 'success');
});

btnReset.addEventListener('click', () => {
  if (!state.originalURL) return;
  if (!confirm('Bạn có chắc chắn muốn đặt lại toàn bộ về ảnh gốc ban đầu?')) return;
  state.history.push({ url: state.currentURL, blob: state.currentBlob });
  state.redoStack = [];
  btnUndo.disabled = false;
  state.currentURL = state.originalURL;
  state.currentBlob = state.originalBlob;
  state.processedURL = state.originalURL;
  updateImageViews(state.originalURL, state.originalURL);
  resetEnhanceSlidersSilent();
  setProcStatus('♻️ Đã khôi phục ảnh gốc', 'success');
});

// ================= DOWNLOAD OPTIONS =================
document.querySelectorAll('[data-format]').forEach(link => {
  link.addEventListener('click', (e) => {
    e.preventDefault();
    const format = link.dataset.format;
    downloadProcessedImage(format);
  });
});

function downloadProcessedImage(format = 'png') {
  if (!state.processedURL) return;
  const img = new Image();
  img.onload = () => {
    const canvas = document.createElement('canvas');
    canvas.width = img.naturalWidth || img.width;
    canvas.height = img.naturalHeight || img.height;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(img, 0, 0);

    const mime = format === 'jpeg' ? 'image/jpeg' : (format === 'webp' ? 'image/webp' : 'image/png');
    const quality = format === 'jpeg' ? 0.92 : undefined;
    const ext = format === 'jpeg' ? 'jpg' : format;

    canvas.toBlob((blob) => {
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `dsp_edited_${Date.now()}.${ext}`;
      a.click();
      URL.revokeObjectURL(url);
    }, mime, quality);
  };
  img.src = state.processedURL;
}

// ================= TAB 1: REAL-TIME LIVE ENHANCE =================
const enhanceInputs = [
  'enh-brightness',
  'enh-contrast',
  'enh-gamma',
  'enh-clahe',
  'enh-saturation',
  'enh-hue',
  'enh-temp',
  'enh-tint',
  'enh-denoise',
  'enh-sharpen',
  'enh-upscale'
];

const enhanceCheckboxes = [
  'enh-histeq',
  'enh-autowb',
  'enh-hdr'
];

let liveEnhanceTimer = null;
let liveEnhanceController = null;
let liveEnhanceSeq = 0;

function isEnhanceDefault() {
  const b = parseFloat(document.getElementById('enh-brightness')?.value) || 0;
  const c = parseFloat(document.getElementById('enh-contrast')?.value) || 1.0;
  const g = parseFloat(document.getElementById('enh-gamma')?.value) || 1.0;
  const clahe = parseFloat(document.getElementById('enh-clahe')?.value) || 0;
  const sat = parseFloat(document.getElementById('enh-saturation')?.value) || 1.0;
  const hue = parseFloat(document.getElementById('enh-hue')?.value) || 0;
  const temp = parseFloat(document.getElementById('enh-temp')?.value) || 0;
  const tint = parseFloat(document.getElementById('enh-tint')?.value) || 0;
  const denoise = parseFloat(document.getElementById('enh-denoise')?.value) || 0;
  const sharp = parseFloat(document.getElementById('enh-sharpen')?.value) || 0;
  const up = parseInt(document.getElementById('enh-upscale')?.value, 10) || 1;
  const histeq = document.getElementById('enh-histeq')?.checked || false;
  const autowb = document.getElementById('enh-autowb')?.checked || false;
  const hdr = document.getElementById('enh-hdr')?.checked || false;

  return b === 0 &&
         Math.abs(c - 1.0) < 0.001 &&
         Math.abs(g - 1.0) < 0.001 &&
         clahe === 0 &&
         Math.abs(sat - 1.0) < 0.001 &&
         hue === 0 &&
         temp === 0 &&
         tint === 0 &&
         denoise === 0 &&
         sharp === 0 &&
         up === 1 &&
         !histeq &&
         !autowb &&
         !hdr;
}

function resetEnhanceSlidersSilent() {
  const setVal = (id, val, dispId, suffix = '') => {
    const el = document.getElementById(id);
    const disp = document.getElementById(dispId);
    if (el) el.value = val;
    if (disp) disp.textContent = val + suffix;
  };
  setVal('enh-brightness', 0, 'v-enh-bri');
  setVal('enh-contrast', 1.0, 'v-enh-con');
  setVal('enh-gamma', 1.0, 'v-enh-gam');
  setVal('enh-clahe', 0.0, 'v-enh-clahe');
  setVal('enh-saturation', 1.0, 'v-enh-sat');
  setVal('enh-hue', 0, 'v-enh-hue', '°');
  setVal('enh-temp', 0, 'v-enh-temp');
  setVal('enh-tint', 0, 'v-enh-tint');
  setVal('enh-denoise', 0, 'v-enh-denoise');
  setVal('enh-sharpen', 0, 'v-enh-sharp');
  setVal('enh-upscale', 1, 'v-enh-up', 'x');

  if (document.getElementById('enh-histeq')) document.getElementById('enh-histeq').checked = false;
  if (document.getElementById('enh-autowb')) document.getElementById('enh-autowb').checked = false;
  if (document.getElementById('enh-hdr')) document.getElementById('enh-hdr').checked = false;
}

function triggerLiveEnhance(immediate = false) {
  if (!state.currentURL) return;

  // Nếu tất cả thanh trượt đều ở giá trị mặc định, khôi phục ảnh sạch ngay lập tức
  if (isEnhanceDefault()) {
    if (liveEnhanceTimer) clearTimeout(liveEnhanceTimer);
    if (liveEnhanceController) {
      liveEnhanceController.abort();
      liveEnhanceController = null;
    }
    state.processedURL = state.currentURL;
    updateImageViews(state.currentURL, state.currentURL);
    if (state.originalHistogramData) {
      state.histogramData = state.originalHistogramData;
      drawHistogram();
    }
    setProcStatus('✓ Mặc định', 'normal');
    return;
  }

  if (liveEnhanceTimer) clearTimeout(liveEnhanceTimer);

  const delay = immediate ? 0 : 45; // 45ms debounce: chuyển động siêu mượt
  liveEnhanceTimer = setTimeout(async () => {
    await executeLiveEnhance();
  }, delay);
}

async function executeLiveEnhance() {
  if (!state.currentURL) return;

  const currentSeq = ++liveEnhanceSeq;

  // Hủy request cũ đang thực hiện dở dang nếu có
  if (liveEnhanceController) {
    liveEnhanceController.abort();
  }
  liveEnhanceController = new AbortController();
  const signal = liveEnhanceController.signal;

  setProcStatus('⚡ Đang cập nhật...', 'loading');

  try {
    const blob = state.currentBlob || dataURLtoBlob(state.currentURL);
    const fd = new FormData();
    fd.append('file', blob, 'image.png');
    fd.append('brightness', document.getElementById('enh-brightness').value);
    fd.append('contrast', document.getElementById('enh-contrast').value);
    fd.append('gamma', document.getElementById('enh-gamma').value);
    fd.append('temperature', document.getElementById('enh-temp').value);
    fd.append('tint', document.getElementById('enh-tint').value);
    fd.append('saturation', document.getElementById('enh-saturation').value);
    fd.append('hue', document.getElementById('enh-hue').value);
    fd.append('denoise', document.getElementById('enh-denoise').value);
    fd.append('sharpen', document.getElementById('enh-sharpen').value);
    fd.append('clahe', document.getElementById('enh-clahe').value);
    fd.append('hist_eq', document.getElementById('enh-histeq').checked ? 1 : 0);
    fd.append('auto_wb', document.getElementById('enh-autowb').checked ? 1 : 0);
    fd.append('hdr', document.getElementById('enh-hdr').checked ? 1 : 0);
    fd.append('upscale', document.getElementById('enh-upscale').value);

    const res = await fetch('/api/enhance', {
      method: 'POST',
      body: fd,
      signal: signal
    });

    if (!res.ok) {
      if (currentSeq === liveEnhanceSeq) {
        setProcStatus('⚠️ Lỗi xử lý', 'error');
      }
      return;
    }

    const data = await res.json();
    if (currentSeq !== liveEnhanceSeq) return;

    state.processedURL = data.image;
    updateImageViews(state.currentURL, data.image);

    if (data.histogram) {
      state.histogramData = data.histogram;
      drawHistogram();
    }

    setProcStatus('✓ Đã cập nhật', 'success');
  } catch (err) {
    if (err.name === 'AbortError') return;
    if (currentSeq === liveEnhanceSeq) {
      setProcStatus('⚠️ Lỗi kết nối', 'error');
    }
  }
}

// Lắng nghe sự kiện di chuyển thanh trượt để tự động đổi ảnh ngay lập tức
enhanceInputs.forEach(id => {
  const el = document.getElementById(id);
  if (el) {
    el.addEventListener('input', () => triggerLiveEnhance(false));
    el.addEventListener('change', () => triggerLiveEnhance(true));
  }
});

enhanceCheckboxes.forEach(id => {
  const el = document.getElementById(id);
  if (el) {
    el.addEventListener('change', () => triggerLiveEnhance(true));
  }
});

const btnRunEnh = document.getElementById('btnRunEnhance');
if (btnRunEnh) {
  btnRunEnh.addEventListener('click', () => executeLiveEnhance());
}

document.getElementById('btnResetEnhance').addEventListener('click', () => {
  resetEnhanceSlidersSilent();
  triggerLiveEnhance(true);
});

// ================= TAB 2: FILTERS & FFT ACTIONS =================
const filterCat = document.getElementById('filterCategory');
const rowKsize = document.getElementById('row-ksize');
const rowSigma = document.getElementById('row-sigma');
const rowCanny = document.getElementById('row-canny');
const rowBinaryTh = document.getElementById('row-binary-th');
const rowFftParams = document.getElementById('row-fft-params');
const fftSpectrumBox = document.getElementById('fftSpectrumContainer');

filterCat.addEventListener('change', () => {
  const val = filterCat.value;
  // Reset all conditional rows
  rowKsize.style.display = 'none';
  rowSigma.style.display = 'none';
  rowCanny.style.display = 'none';
  rowBinaryTh.style.display = 'none';
  rowFftParams.style.display = 'none';
  fftSpectrumBox.style.display = 'none';

  if (val.startsWith('fft_')) {
    rowFftParams.style.display = 'block';
  } else if (val === 'gaussian') {
    rowKsize.style.display = 'block';
    rowSigma.style.display = 'block';
  } else if (val === 'median' || val === 'box' || val === 'bilateral' || val === 'laplacian') {
    rowKsize.style.display = 'block';
  } else if (val === 'canny') {
    rowCanny.style.display = 'block';
  } else if (val === 'binary_threshold') {
    rowBinaryTh.style.display = 'block';
  }

  // Tự động cập nhật bộ lọc khi đổi loại lọc
  triggerLiveFilter();
});
filterCat.dispatchEvent(new Event('change'));

let liveFilterTimer = null;
function triggerLiveFilter() {
  if (!state.currentURL) return;
  if (liveFilterTimer) clearTimeout(liveFilterTimer);
  liveFilterTimer = setTimeout(async () => {
    const fType = filterCat.value;
    const blob = state.currentBlob || dataURLtoBlob(state.currentURL);
    const fd = new FormData();
    fd.append('file', blob, 'image.png');
    fd.append('filter_type', fType);
    fd.append('ksize', document.getElementById('flt-ksize').value);
    fd.append('sigma', document.getElementById('flt-sigma').value);
    fd.append('canny_th1', document.getElementById('flt-canny-th1').value);
    fd.append('canny_th2', document.getElementById('flt-canny-th2').value);
    fd.append('binary_th', document.getElementById('flt-binth').value);
    fd.append('cutoff', document.getElementById('flt-fft-cutoff').value);
    fd.append('order', document.getElementById('flt-fft-order').value);

    setProcStatus('⚡ Đang xử lý bộ lọc...', 'loading');
    try {
      const res = await fetch('/api/filter', { method: 'POST', body: fd });
      if (res.ok) {
        const data = await res.json();
        state.processedURL = data.image;
        updateImageViews(state.currentURL, data.image);
        if (data.spectrum) {
          fftSpectrumBox.style.display = 'block';
          document.getElementById('spectrumImg').src = data.spectrum;
        }
        if (data.histogram) {
          state.histogramData = data.histogram;
          drawHistogram();
        }
        setProcStatus('✓ Đã cập nhật bộ lọc', 'success');
      }
    } catch (err) {
      console.warn(err);
    }
  }, 60);
}

['flt-ksize', 'flt-sigma', 'flt-canny-th1', 'flt-canny-th2', 'flt-binth', 'flt-fft-cutoff', 'flt-fft-order'].forEach(id => {
  const el = document.getElementById(id);
  if (el) {
    el.addEventListener('input', triggerLiveFilter);
  }
});

document.getElementById('btnRunFilter').addEventListener('click', async (e) => {
  triggerLiveFilter();
});

// ================= TAB 3: TRANSFORM & GEOMETRY ACTIONS =================
let transRot90 = 0;

let liveTransformTimer = null;
function triggerLiveTransform() {
  if (!state.currentURL) return;
  if (liveTransformTimer) clearTimeout(liveTransformTimer);
  liveTransformTimer = setTimeout(async () => {
    const blob = state.currentBlob || dataURLtoBlob(state.currentURL);
    const fd = new FormData();
    fd.append('file', blob, 'image.png');
    fd.append('auto_rotate', document.getElementById('trans-autorotate').checked ? 1 : 0);
    fd.append('rotate_slider', document.getElementById('trans-rot').value);
    fd.append('rotate_90', transRot90);
    fd.append('flip_h', document.getElementById('trans-fliph').checked ? 1 : 0);
    fd.append('flip_v', document.getElementById('trans-flipv').checked ? 1 : 0);
    fd.append('auto_crop', document.getElementById('trans-autocrop').checked ? 1 : 0);
    fd.append('crop_x', document.getElementById('cropX').value || 0);
    fd.append('crop_y', document.getElementById('cropY').value || 0);
    fd.append('crop_w', document.getElementById('cropW').value || 0);
    fd.append('crop_h', document.getElementById('cropH').value || 0);
    fd.append('scale_pct', document.getElementById('trans-scale').value);
    fd.append('translate_x', document.getElementById('trans-tx').value);
    fd.append('translate_y', document.getElementById('trans-ty').value);
    fd.append('shear_x', document.getElementById('trans-shx').value);

    // Reset 90 deg counter
    transRot90 = 0;

    setProcStatus('⚡ Đang biến đổi...', 'loading');
    try {
      const res = await fetch('/api/transform', { method: 'POST', body: fd });
      if (res.ok) {
        const data = await res.json();
        state.processedURL = data.image;
        updateImageViews(state.currentURL, data.image);
        if (data.detected_angle) {
          document.getElementById('autoRotateResult').textContent = `Góc nghiêng phát hiện: ${data.detected_angle}°`;
        }
        if (data.width && data.height) {
          infoDims.textContent = `${data.width} × ${data.height} px`;
          document.getElementById('cropW').value = data.width;
          document.getElementById('cropH').value = data.height;
        }
        if (data.histogram) {
          state.histogramData = data.histogram;
          drawHistogram();
        }
        setProcStatus('✓ Đã biến đổi', 'success');
      }
    } catch (err) {
      console.warn(err);
    }
  }, 60);
}

['trans-rot', 'trans-tx', 'trans-ty', 'trans-shx', 'trans-scale'].forEach(id => {
  const el = document.getElementById(id);
  if (el) {
    el.addEventListener('input', triggerLiveTransform);
  }
});

['trans-fliph', 'trans-flipv', 'trans-autorotate'].forEach(id => {
  const el = document.getElementById(id);
  if (el) {
    el.addEventListener('change', triggerLiveTransform);
  }
});

document.getElementById('btnRot90CW').addEventListener('click', () => {
  transRot90 = 1;
  triggerLiveTransform();
});
document.getElementById('btnRot90CCW').addEventListener('click', () => {
  transRot90 = 3;
  triggerLiveTransform();
});
document.getElementById('btnRot180').addEventListener('click', () => {
  transRot90 = 2;
  triggerLiveTransform();
});

document.getElementById('btnRunTransform').addEventListener('click', async (e) => {
  triggerLiveTransform();
});

document.getElementById('btnResetTransform').addEventListener('click', () => {
  document.getElementById('trans-autorotate').checked = false;
  document.getElementById('trans-fliph').checked = false;
  document.getElementById('trans-flipv').checked = false;
  document.getElementById('trans-autocrop').checked = false;
  const resetSlider = (id, val) => {
    const el = document.getElementById(id);
    if (el) { el.value = val; el.dispatchEvent(new Event('input')); }
  };
  resetSlider('trans-rot', 0);
  resetSlider('trans-tx', 0);
  resetSlider('trans-ty', 0);
  resetSlider('trans-shx', 0);
  resetSlider('trans-scale', 100);
});

// ================= TAB 4: SEGMENTATION & BACKGROUND REMOVAL =================
const segMode = document.getElementById('segMode');
const segAdaptiveParams = document.getElementById('segAdaptiveParams');
const segColorParams = document.getElementById('segColorParams');

segMode.addEventListener('change', () => {
  const val = segMode.value;
  if (val === 'color_range') {
    segAdaptiveParams.style.display = 'none';
    segColorParams.style.display = 'block';
  } else if (val === 'otsu' || val === 'coins' || val === 'coins_touching') {
    segAdaptiveParams.style.display = 'none';
    segColorParams.style.display = 'none';
  } else {
    segAdaptiveParams.style.display = 'block';
    segColorParams.style.display = 'none';
  }
});

// Color preset chips
document.querySelectorAll('[data-hsv]').forEach(btn => {
  btn.addEventListener('click', (e) => {
    e.preventDefault();
    const [hmin, hmax, smin, smax] = btn.dataset.hsv.split(',').map(Number);
    segHmin.value = hmin;
    segHmax.value = hmax;
    document.getElementById('seg-smin').value = smin;
    updateHueDisplay();
    document.getElementById('seg-smin').dispatchEvent(new Event('input'));
  });
});

let measuredCoins = [];
const referenceCoin = document.getElementById('referenceCoin');
const referenceMm = document.getElementById('referenceMm');
function renderSizes() {
  const reference = measuredCoins.find(o => o.id === Number(referenceCoin.value));
  const scale = reference && referenceMm.valueAsNumber / reference.diameter_px;
  const groups = [];
  for (const coin of measuredCoins) {
    let group = groups[groups.length - 1];
    if (!group || coin.diameter_px > group.min * 1.10) {
      group = {min: coin.diameter_px, count: 0};
      groups.push(group);
    }
    group.max = coin.diameter_px;
    group.count++;
    const label = document.getElementById('diameter-' + coin.id);
    label.textContent = coin.diameter_px.toFixed(1) + ' px' +
      (Number.isFinite(scale) && scale > 0 ? ' · ' + (coin.diameter_px * scale).toFixed(1) + ' mm' : '');
  }
  document.getElementById('sizeGroups').textContent = 'Nhóm đường kính (chênh tối đa 10%): ' +
    groups.map(g => g.min.toFixed(1) + '–' + g.max.toFixed(1) + ' px (' + g.count + ' xu)').join(', ');
}
referenceCoin.addEventListener('change', renderSizes);
referenceMm.addEventListener('input', renderSizes);

document.getElementById('btnRunSegment').addEventListener('click', async (e) => {
  const isRemoveBg = document.getElementById('seg-remove-bg').checked ? 1 : 0;
  const data = await callAPI('/api/segment', {
    mode: segMode.value,
    block_size: document.getElementById('seg-bs').value,
    C: document.getElementById('seg-C').value,
    invert: document.getElementById('seg-invert').checked ? 1 : 0,
    morph_op: document.getElementById('segMorphOp').value,
    morph_ksize: document.getElementById('segMorphKsize').value,
    min_area: document.getElementById('seg-minarea').value,
    remove_bg: isRemoveBg,
    h_min: segHmin.value,
    h_max: segHmax.value,
    s_min: document.getElementById('seg-smin').value,
  }, e.currentTarget);

  if (!data) return;

  // Hiển thị ảnh nhị phân và ảnh đánh dấu
  for (const [name, url] of Object.entries({Original: data.original, Foreground: data.foreground, Core: data.cores})) {
    document.getElementById('seg' + name + 'Box').hidden = !url;
    if (url) document.getElementById('seg' + name + 'Img').src = url;
  }
  document.getElementById('segBinaryImg').src = data.binary;
  document.getElementById('segAnnotatedImg').src = data.annotated;

  // Cập nhật lên preview chính
  if (isRemoveBg) {
    state.processedURL = data.transparent;
  } else {
    state.processedURL = data.annotated;
  }
  updateImageViews(state.currentURL, state.processedURL);

  // Hiển thị thư viện đối tượng
  document.getElementById('segCountLabel').textContent = `Tìm thấy ${data.count} đối tượng`;
  const gallery = document.getElementById('objectsGallery');
  gallery.innerHTML = '';
  measuredCoins = data.objects.filter(o => o.diameter_px > 0).sort((a,b) => a.diameter_px - b.diameter_px);
  document.getElementById('coinSizes').hidden = !measuredCoins.length;
  referenceCoin.replaceChildren(...measuredCoins.map(o => new Option('#' + o.id, o.id)));
  referenceMm.value = '';

  if (!data.objects || data.objects.length === 0) {
    gallery.innerHTML = '<p style="color:#64748b; font-size:12px; grid-column:1/-1;">Không phát hiện đối tượng nào. Hãy thử giảm "Diện tích tối thiểu" hoặc đổi chế độ.</p>';
    return;
  }

  data.objects.forEach(obj => {
    const card = document.createElement('div');
    card.className = 'obj-card';
    card.innerHTML = `
      <img src="${obj.image}" alt="Object #${obj.id}" />
      <div class="obj-meta">
        <span>#${obj.id}</span>
        <span>${obj.area} px²</span>
        <span id="diameter-${obj.id}"></span>
      </div>
      <a class="btn btn-secondary" download="object_${obj.id}.png" href="${obj.image}">Tải PNG</a>
    `;
    gallery.appendChild(card);
  });
  renderSizes();
});

// ================= HISTOGRAM VISUALIZATION (CANVAS) =================
document.querySelectorAll('.hist-tab').forEach(tab => {
  tab.addEventListener('click', () => {
    document.querySelectorAll('.hist-tab').forEach(t => t.classList.remove('active'));
    tab.classList.add('active');
    state.activeHistChannel = tab.dataset.channel;
    drawHistogram();
  });
});

function drawHistogram() {
  if (!state.histogramData || !histCanvas) return;
  const ctx = histCanvas.getContext('2d');
  const w = histCanvas.width;
  const h = histCanvas.height;
  ctx.clearRect(0, 0, w, h);

  const channel = state.activeHistChannel;
  const data = state.histogramData;

  const drawChannelLine = (arr, strokeColor, fillColor) => {
    const maxVal = Math.max(...arr) || 1;
    ctx.beginPath();
    ctx.moveTo(0, h);
    for (let i = 0; i < 256; i++) {
      const x = (i / 255) * w;
      const val = arr[i];
      const y = h - (val / maxVal) * (h - 8);
      ctx.lineTo(x, y);
    }
    ctx.lineTo(w, h);
    ctx.closePath();
    ctx.fillStyle = fillColor;
    ctx.fill();
    ctx.strokeStyle = strokeColor;
    ctx.lineWidth = 1.5;
    ctx.stroke();
  };

  if (channel === 'gray') {
    drawChannelLine(data.gray, '#cbd5e1', 'rgba(203, 213, 225, 0.25)');
  } else if (channel === 'r') {
    drawChannelLine(data.r, '#ef4444', 'rgba(239, 68, 68, 0.3)');
  } else if (channel === 'g') {
    drawChannelLine(data.g, '#10b981', 'rgba(16, 185, 129, 0.3)');
  } else if (channel === 'b') {
    drawChannelLine(data.b, '#3b82f6', 'rgba(59, 130, 246, 0.3)');
  } else if (channel === 'all') {
    drawChannelLine(data.r, '#ef4444', 'rgba(239, 68, 68, 0.15)');
    drawChannelLine(data.g, '#10b981', 'rgba(16, 185, 129, 0.15)');
    drawChannelLine(data.b, '#3b82f6', 'rgba(59, 130, 246, 0.15)');
  }
}

// ================= TAB 5: COIN SEGMENTATION, COUNTING & CLASSIFICATION =================
function activateToolTab(tabName) {
  document.querySelectorAll('.tool-tab').forEach(t => {
    t.classList.toggle('active', t.dataset.tab === tabName);
  });
  document.querySelectorAll('.tool-panel').forEach(p => {
    p.classList.toggle('active', p.id === 'tab-' + tabName);
  });
}

const btnJumpCoins = document.getElementById('btnJumpCoins');
if (btnJumpCoins) {
  btnJumpCoins.addEventListener('click', () => {
    activateToolTab('coins');
    if (state.currentURL) runCoinAnalysis();
  });
}

// Bind coin parameter sliders
bindSlider('coin-minarea', 'v-coin-minarea', ' px²');
bindSlider('coin-mincirc', 'v-coin-mincirc');
bindSlider('coin-peak', 'v-coin-peak');
bindSlider('coin-tol', 'v-coin-tol', '%');

const coinState = {
  lastResult: null,
  activeClassFilter: null,
  customRows: [
    { name: '200 đồng', value: 200, diameter_mm: 20.0, material: 'silver' },
    { name: '500 đồng', value: 500, diameter_mm: 22.0, material: 'silver' },
    { name: '1.000 đồng', value: 1000, diameter_mm: 19.0, material: 'gold' },
    { name: '2.000 đồng', value: 2000, diameter_mm: 23.5, material: 'gold' },
    { name: '5.000 đồng', value: 5000, diameter_mm: 25.5, material: 'gold' },
  ],
};

const coinClassifyModeEl = document.getElementById('coinClassifyMode');
const coinAutoClusterBox = document.getElementById('coinAutoClusterBox');
const coinDenomBox = document.getElementById('coinDenomBox');
const coinCurrencyPresetEl = document.getElementById('coinCurrencyPreset');
const customCatalogEditor = document.getElementById('customCatalogEditor');
const customCatalogRowsEl = document.getElementById('customCatalogRows');
const coinScaleModeEl = document.getElementById('coinScaleMode');
const coinRefScaleBox = document.getElementById('coinRefScaleBox');
const coinManualScaleBox = document.getElementById('coinManualScaleBox');
const coinRefSelect = document.getElementById('coinRefSelect');
const coinRefMm = document.getElementById('coinRefMm');
const coinManualMmPx = document.getElementById('coinManualMmPx');

function syncCoinModePanels() {
  if (!coinClassifyModeEl) return;
  const mode = coinClassifyModeEl.value;
  const isDenom = (mode === 'denomination');
  const isAutoSize = (mode === 'auto_combined' || mode === 'auto_size');
  if (coinAutoClusterBox) coinAutoClusterBox.style.display = isAutoSize ? 'block' : 'none';
  if (coinDenomBox) coinDenomBox.style.display = isDenom ? 'block' : 'none';
  if (customCatalogEditor && coinCurrencyPresetEl) {
    customCatalogEditor.style.display = (isDenom && coinCurrencyPresetEl.value === 'CUSTOM') ? 'block' : 'none';
  }
}

function syncCoinScalePanels() {
  if (!coinScaleModeEl) return;
  const sm = coinScaleModeEl.value;
  if (coinRefScaleBox) coinRefScaleBox.style.display = (sm === 'reference') ? 'block' : 'none';
  if (coinManualScaleBox) coinManualScaleBox.style.display = (sm === 'manual') ? 'block' : 'none';
}

function renderCustomCatalogRows() {
  if (!customCatalogRowsEl) return;
  customCatalogRowsEl.innerHTML = '';
  coinState.customRows.forEach((row, idx) => {
    const div = document.createElement('div');
    div.className = 'custom-cat-row';
    div.innerHTML = `
      <input type="text" value="${row.name}" placeholder="Tên loại" data-field="name" data-idx="${idx}" />
      <input type="number" step="any" value="${row.value}" placeholder="Giá trị" data-field="value" data-idx="${idx}" />
      <input type="number" step="0.05" min="1" value="${row.diameter_mm}" placeholder="mm" data-field="diameter_mm" data-idx="${idx}" />
      <select data-field="material" data-idx="${idx}">
        <option value="any" ${row.material === 'any' ? 'selected' : ''}>Mọi màu</option>
        <option value="silver" ${row.material === 'silver' ? 'selected' : ''}>Bạc</option>
        <option value="gold" ${row.material === 'gold' ? 'selected' : ''}>Vàng đồng</option>
        <option value="copper" ${row.material === 'copper' ? 'selected' : ''}>Đồng đỏ</option>
        <option value="bimetallic" ${row.material === 'bimetallic' ? 'selected' : ''}>Lưỡng kim</option>
      </select>
      <button type="button" class="custom-cat-del" data-del="${idx}" title="Xóa dòng">×</button>
    `;
    customCatalogRowsEl.appendChild(div);
  });

  customCatalogRowsEl.querySelectorAll('input, select').forEach(inp => {
    inp.addEventListener('change', (e) => {
      const i = Number(e.target.dataset.idx);
      const field = e.target.dataset.field;
      if (field === 'value' || field === 'diameter_mm') {
        coinState.customRows[i][field] = parseFloat(e.target.value) || 0;
      } else {
        coinState.customRows[i][field] = e.target.value;
      }
      if (coinState.lastResult) scheduleCoinReanalyze();
    });
  });

  customCatalogRowsEl.querySelectorAll('[data-del]').forEach(btn => {
    btn.addEventListener('click', () => {
      const i = Number(btn.dataset.del);
      if (coinState.customRows.length <= 1) return;
      coinState.customRows.splice(i, 1);
      renderCustomCatalogRows();
      if (coinState.lastResult) scheduleCoinReanalyze();
    });
  });
}

const btnAddCustomDenom = document.getElementById('btnAddCustomDenom');
if (btnAddCustomDenom) {
  btnAddCustomDenom.addEventListener('click', () => {
    coinState.customRows.push({ name: `Loại ${coinState.customRows.length + 1}`, value: 1000, diameter_mm: 21.0, material: 'any' });
    renderCustomCatalogRows();
  });
}

renderCustomCatalogRows();
syncCoinModePanels();
syncCoinScalePanels();

let coinReanalyzeTimer = null;
function scheduleCoinReanalyze(delay = 140) {
  if (!state.currentURL) return;
  if (coinReanalyzeTimer) clearTimeout(coinReanalyzeTimer);
  coinReanalyzeTimer = setTimeout(() => {
    runCoinAnalysis(false);
  }, delay);
}

if (coinClassifyModeEl) {
  coinClassifyModeEl.addEventListener('change', () => {
    syncCoinModePanels();
    if (coinState.lastResult) scheduleCoinReanalyze(40);
  });
}

if (coinCurrencyPresetEl) {
  coinCurrencyPresetEl.addEventListener('change', () => {
    syncCoinModePanels();
    if (coinState.lastResult) scheduleCoinReanalyze(40);
  });
}

if (coinScaleModeEl) {
  coinScaleModeEl.addEventListener('change', () => {
    syncCoinScalePanels();
    if (coinState.lastResult) scheduleCoinReanalyze(40);
  });
}

['coinSegMethod', 'coinNumClusters', 'coinRefSelect', 'coin-remove-bg'].forEach(id => {
  const el = document.getElementById(id);
  if (el) {
    el.addEventListener('change', () => {
      if (coinState.lastResult) scheduleCoinReanalyze(40);
    });
  }
});

['coin-tol', 'coin-minarea', 'coin-mincirc', 'coin-peak', 'coinRefMm', 'coinManualMmPx'].forEach(id => {
  const el = document.getElementById(id);
  if (el) {
    el.addEventListener('input', () => {
      if (coinState.lastResult) scheduleCoinReanalyze(160);
    });
  }
});

// Quick reference mm preset chips
document.querySelectorAll('[data-refmm]').forEach(chip => {
  chip.addEventListener('click', () => {
    if (coinRefMm) {
      coinRefMm.value = chip.dataset.refmm;
      if (coinState.lastResult) scheduleCoinReanalyze(40);
    }
  });
});

function buildCoinRequestParams() {
  const tolPct = parseFloat(document.getElementById('coin-tol')?.value) || 10;
  return {
    seg_method: document.getElementById('coinSegMethod')?.value || 'hough_watershed',
    classify_mode: coinClassifyModeEl?.value || 'auto_combined',
    currency_preset: coinCurrencyPresetEl?.value || 'VND',
    custom_catalog: JSON.stringify({ currency: 'CUSTOM', coins: coinState.customRows }),
    scale_mode: coinScaleModeEl?.value || 'auto',
    ref_coin_id: parseInt(coinRefSelect?.value || '0', 10) || 0,
    ref_diameter_mm: parseFloat(coinRefMm?.value || '0') || 0,
    manual_mm_per_px: parseFloat(coinManualMmPx?.value || '0') || 0,
    size_tolerance: (tolPct / 100.0).toFixed(3),
    num_clusters: parseInt(document.getElementById('coinNumClusters')?.value || '0', 10) || 0,
    min_area: parseInt(document.getElementById('coin-minarea')?.value || '100', 10) || 100,
    min_circularity: parseFloat(document.getElementById('coin-mincirc')?.value || '0.78') || 0.78,
    peak_ratio: parseFloat(document.getElementById('coin-peak')?.value || '0.45') || 0.45,
    remove_bg: document.getElementById('coin-remove-bg')?.checked ? 1 : 0,
  };
}

async function runCoinAnalysis(useButtonSpinner = true) {
  const btn = useButtonSpinner ? document.getElementById('btnRunCoinAnalyze') : null;
  setProcStatus('🪙 Đang tách, đếm & phân loại xu...', 'loading');
  const params = buildCoinRequestParams();
  const data = await callAPI('/api/coins/analyze', params, btn);
  if (!data) {
    setProcStatus('⚠️ Lỗi phân tích xu', 'error');
    return;
  }

  coinState.lastResult = data;
  coinState.activeClassFilter = null;

  // Cập nhật danh sách chọn đồng chuẩn giữ nguyên lựa chọn hiện tại nếu hợp lệ
  if (coinRefSelect) {
    const prevId = Number(coinRefSelect.value);
    coinRefSelect.innerHTML = '';
    if (!data.coins.length) {
      coinRefSelect.add(new Option('-- Không có xu --', '0'));
    } else {
      data.coins.forEach(c => {
        coinRefSelect.add(new Option(`#${c.id} (${c.diameter_px.toFixed(1)} px · ${c.material_label})`, String(c.id)));
      });
      if (data.coins.some(c => c.id === prevId)) {
        coinRefSelect.value = String(prevId);
      }
    }
  }

  // Hiển thị khung kết quả
  document.getElementById('coinResultsSection').style.display = 'block';
  document.getElementById('kpiTotalCoins').textContent = data.summary.total_coins;
  document.getElementById('kpiTotalClasses').textContent = data.summary.num_classes;

  const moneyCard = document.getElementById('kpiMoneyCard');
  if (data.summary.formatted_total_value) {
    moneyCard.style.display = 'flex';
    document.getElementById('kpiTotalMoney').textContent = data.summary.formatted_total_value;
  } else {
    moneyCard.style.display = 'none';
  }

  const scaleBadge = document.getElementById('coinScaleInfo');
  scaleBadge.textContent = `📐 ${data.summary.scale_source}` +
    (data.summary.total_coins > 0
      ? ` • Đường kính: ${data.summary.min_diameter_px}–${data.summary.max_diameter_px} px`
      : '');

  const warnBox = document.getElementById('coinCalibWarning');
  if (data.summary.calibration_warning) {
    warnBox.style.display = 'block';
    warnBox.textContent = '💡 ' + data.summary.calibration_warning;
  } else {
    warnBox.style.display = 'none';
  }

  // Cập nhật các bước xử lý ảnh trung gian
  document.getElementById('coinStepPreImg').src = data.steps.preprocessed;
  document.getElementById('coinStepFgImg').src = data.steps.foreground;
  document.getElementById('coinStepDistImg').src = data.steps.distance_map;
  document.getElementById('coinStepAnnImg').src = data.steps.annotated;

  document.querySelectorAll('.coin-step-card').forEach(card => {
    card.classList.toggle('active-step', card.dataset.step === 'annotated');
  });

  // Cập nhật màn hình xem chính & histogram
  const showTrans = document.getElementById('coin-remove-bg')?.checked;
  state.processedURL = showTrans ? data.steps.transparent : data.steps.annotated;
  updateImageViews(state.currentURL, state.processedURL);

  if (data.histogram) {
    state.histogramData = data.histogram;
    drawHistogram();
  }

  renderCoinClassBreakdown(data.classes);
  renderCoinCardsGallery(data.coins);

  setProcStatus(`✓ Đếm được ${data.count} đồng xu (${data.summary.num_classes} loại)`, 'success');
}

function renderCoinClassBreakdown(classes) {
  const listEl = document.getElementById('coinClassList');
  if (!listEl) return;
  listEl.innerHTML = '';

  if (!classes || classes.length === 0) {
    listEl.innerHTML = '<p style="font-size:12px; color:var(--text-dim);">Không tìm thấy đồng xu nào phù hợp. Hãy thử đổi thuật toán tách hoặc giảm ngưỡng độ tròn.</p>';
    return;
  }

  classes.forEach(cls => {
    const item = document.createElement('div');
    item.className = 'coin-class-item' + (coinState.activeClassFilter === cls.class_id ? ' active-filter' : '');
    const mmPart = cls.mean_diameter_mm ? ` (~${cls.mean_diameter_mm.toFixed(1)} mm)` : '';
    const subMoney = cls.formatted_subtotal ? `<span class="coin-class-subtotal">${cls.formatted_subtotal}</span>` : `<span>${cls.percentage}%</span>`;

    item.innerHTML = `
      <div class="coin-class-top">
        <div class="coin-class-title">
          <span class="class-color-dot" style="background:${cls.color_hex};"></span>
          <span>${cls.label}</span>
        </div>
        <span class="coin-class-count">${cls.count} xu</span>
      </div>
      <div class="coin-class-sub">
        <span>Ø TB: ${cls.mean_diameter_px.toFixed(1)} px${mmPart} · ${cls.material_label}</span>
        ${subMoney}
      </div>
      <div class="coin-bar-track">
        <div class="coin-bar-fill" style="width:${cls.percentage}%; background:${cls.color_hex};"></div>
      </div>
    `;

    item.addEventListener('click', () => {
      if (coinState.activeClassFilter === cls.class_id) {
        coinState.activeClassFilter = null;
      } else {
        coinState.activeClassFilter = cls.class_id;
      }
      renderCoinClassBreakdown(coinState.lastResult.classes);
      renderCoinCardsGallery(coinState.lastResult.coins);
    });

    listEl.appendChild(item);
  });
}

function renderCoinCardsGallery(coins) {
  const grid = document.getElementById('coinGalleryGrid');
  const title = document.getElementById('coinGalleryTitle');
  const btnClear = document.getElementById('btnClearClassFilter');
  if (!grid) return;

  const filtered = coinState.activeClassFilter
    ? coins.filter(c => c.class_id === coinState.activeClassFilter)
    : coins;

  if (btnClear) {
    btnClear.style.display = coinState.activeClassFilter ? 'inline-flex' : 'none';
  }
  if (title) {
    title.textContent = coinState.activeClassFilter
      ? `Đang lọc nhóm (${filtered.length}/${coins.length} xu)`
      : `Chi tiết từng đồng xu (${coins.length} xu)`;
  }

  grid.innerHTML = '';
  filtered.forEach(c => {
    const card = document.createElement('div');
    card.className = 'coin-item-card';
    card.style.borderColor = c.class_color + '66';
    const mmTxt = c.diameter_mm ? ` · ${c.diameter_mm.toFixed(1)}mm` : '';
    card.innerHTML = `
      <span class="coin-item-badge" style="background:${c.class_color};">#${c.id} · ${c.class_label}</span>
      <img src="${c.image}" alt="Xu #${c.id}" />
      <div class="coin-item-meta">
        <div>Ø ${c.diameter_px.toFixed(1)}px${mmTxt}</div>
        <div>Độ tròn: ${c.circularity.toFixed(2)}</div>
      </div>
      <div class="coin-item-mat">
        <span class="mat-swatch" style="background:${c.swatch_hex};"></span>
        <span>${c.material_label}</span>
      </div>
      <a class="btn btn-secondary" style="width:100%; padding:2px 4px; font-size:10px;" download="xu_${c.id}.png" href="${c.image}">⬇ PNG lẻ</a>
    `;
    grid.appendChild(card);
  });
}

const btnClearClassFilter = document.getElementById('btnClearClassFilter');
if (btnClearClassFilter) {
  btnClearClassFilter.addEventListener('click', () => {
    coinState.activeClassFilter = null;
    if (coinState.lastResult) {
      renderCoinClassBreakdown(coinState.lastResult.classes);
      renderCoinCardsGallery(coinState.lastResult.coins);
    }
  });
}

// Click vào ô bước xử lý DSP để xem lớn trên khung chính
document.querySelectorAll('.coin-step-card').forEach(card => {
  card.addEventListener('click', () => {
    if (!coinState.lastResult) return;
    const stepKey = card.dataset.step;
    const imgUrl = coinState.lastResult.steps[stepKey];
    if (!imgUrl) return;
    document.querySelectorAll('.coin-step-card').forEach(c => c.classList.remove('active-step'));
    card.classList.add('active-step');
    state.processedURL = imgUrl;
    updateImageViews(state.currentURL, imgUrl);
  });
});

document.getElementById('btnRunCoinAnalyze')?.addEventListener('click', () => {
  runCoinAnalysis(true);
});

// Tải trọn bộ báo cáo ZIP (Ảnh đánh nhãn + Mặt nạ + CSV Excel + Thư mục từng loại xu)
document.getElementById('btnExportCoinsZip')?.addEventListener('click', async (e) => {
  if (!state.currentURL) return;
  const btn = e.currentTarget;
  const origTxt = btn.textContent;
  btn.disabled = true;
  btn.textContent = '⏳ Đang đóng gói...';
  try {
    const blob = state.currentBlob || dataURLtoBlob(state.currentURL);
    const fd = new FormData();
    fd.append('file', blob, 'coins.png');
    const params = buildCoinRequestParams();
    for (const [k, v] of Object.entries(params)) {
      fd.append(k, v);
    }
    const res = await fetch('/api/coins/export-zip', { method: 'POST', body: fd });
    if (!res.ok) {
      alert('Không xuất được tệp ZIP: ' + (await res.text()));
      return;
    }
    const zipBlob = await res.blob();
    const url = URL.createObjectURL(zipBlob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `phan_loai_dong_xu_${Date.now()}.zip`;
    a.click();
    URL.revokeObjectURL(url);
  } catch (err) {
    alert('Lỗi xuất tệp ZIP: ' + err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = origTxt;
  }
});
