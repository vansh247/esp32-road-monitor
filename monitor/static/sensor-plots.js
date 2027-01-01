const plots = [
  {id: 'accelPlot', keys: ['accel_x', 'accel_y', 'accel_z']},
  {id: 'gyroPlot', keys: ['gyro_x', 'gyro_y', 'gyro_z']},
  {id: 'distancePlot', keys: ['distance_mm']}
];
const plotColors = ['#ff9159', '#dfc768', '#87caba'];
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
let historySamples = [];
let animationFrame;

function drawPlot(plot, progress) {
  const canvas = document.getElementById(plot.id);
  const width = canvas.clientWidth, height = canvas.clientHeight;
  if (!width || !height) return;
  const scale = window.devicePixelRatio || 1;
  const pixelWidth = Math.round(width * scale), pixelHeight = Math.round(height * scale);
  if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
    canvas.width = pixelWidth;
    canvas.height = pixelHeight;
  }
  const ctx = canvas.getContext('2d');
  ctx.setTransform(scale, 0, 0, scale, 0, 0);
  ctx.clearRect(0, 0, width, height);
  const valid = value => Number.isFinite(value) && (plot.id !== 'distancePlot' || value >= 0);
  const values = historySamples.flatMap(row => plot.keys.map(key => row[key])).filter(valid);
  ctx.font = '12px system-ui';
  ctx.fillStyle = '#bfccd2';
  if (!values.length) {
    ctx.fillText(historySamples.length ? 'Waiting for valid readings' : 'Waiting for sensor samples', 12, height / 2);
    return;
  }
  const low = Math.min(0, ...values), high = Math.max(low + 1, ...values);
  const left = 54, right = width - 10, top = 14, bottom = height - 14;
  for (const fraction of [0, 0.5, 1]) {
    const y = bottom - fraction * (bottom - top);
    ctx.fillText((low + fraction * (high - low)).toFixed(1), 5, y + 4);
    ctx.strokeStyle = '#393d35';
    ctx.beginPath(); ctx.moveTo(left, y); ctx.lineTo(right, y); ctx.stroke();
  }
  ctx.save();
  ctx.beginPath(); ctx.rect(left - 2, 0, (right - left) * progress + 4, height); ctx.clip();
  plot.keys.forEach((key, index) => {
    ctx.strokeStyle = ctx.fillStyle = plotColors[index];
    ctx.lineWidth = 1.8;
    ctx.beginPath();
    let connected = false;
    historySamples.forEach((row, i) => {
      if (!valid(row[key])) { connected = false; return; }
      const x = left + i / Math.max(1, historySamples.length - 1) * (right - left);
      const y = bottom - (row[key] - low) / (high - low) * (bottom - top);
      if (connected) ctx.lineTo(x, y);
      else { ctx.moveTo(x, y); ctx.fillRect(x - 1, y - 1, 2, 2); }
      connected = true;
    });
    ctx.stroke();
  });
  ctx.restore();
}

function updatePlots(samples) {
  const previous = historySamples.at(-1);
  historySamples = samples || [];
  cancelAnimationFrame(animationFrame);
  const changed = previous && JSON.stringify(previous) !== JSON.stringify(historySamples.at(-1));
  const start = performance.now();
  function paint(now) {
    const t = reducedMotion.matches || !changed ? 1 : Math.min(1, (now - start) / 220);
    plots.forEach(plot => drawPlot(plot, 0.94 + 0.06 * t));
    if (t < 1) animationFrame = requestAnimationFrame(paint);
  }
  paint(start);
}
window.addEventListener('resize', () => plots.forEach(plot => drawPlot(plot, 1)));
plots.forEach(plot => drawPlot(plot, 1));
