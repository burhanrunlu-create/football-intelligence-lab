// Canlı model (futbol_lab/inplay.py LiveModel.predict ile birebir aynı): maç öncesi λ + skor + kırmızı kart + kalan süre.
// Parametreler StatsBomb verisinin eğitim yarısından öğrenildi (research/results/inplay_study.json).
export const MAX_G = 10;

function pois(lam) {
  const out = [];
  let f = 1;
  for (let k = 0; k <= MAX_G; k++) {
    if (k > 0) f *= k;
    out.push(Math.exp(-lam) * Math.pow(lam, k) / f);
  }
  return out;
}

export function remaining(params, t) {
  const inten = params["yoğunluk"];
  const i = Math.floor(Math.min(Math.max(t, 0), inten.length));
  let cum = 0;
  for (let k = 0; k < i; k++) cum += inten[k];
  return Math.max(0, 1 - cum);
}

const st = (gd) => String(Math.max(-2, Math.min(2, gd)));

export function predict(params, lamH, lamA, t, score = [0, 0], red = [0, 0]) {
  const rem = remaining(params, t);
  const gd = score[0] - score[1];
  let mh = params["durum_çarpanı"][st(gd)] * 1.0;
  let ma = params["durum_çarpanı"][st(-gd)] * 1.0;
  const adv = Math.max(-1, Math.min(1, red[1] - red[0]));
  mh *= params["sayısal_üstünlük_çarpanı"][String(adv)];
  ma *= params["sayısal_üstünlük_çarpanı"][String(-adv)];
  const ph = pois(lamH * rem * mh), pa = pois(lamA * rem * ma);
  let tot = 0;
  const cells = [];
  for (let i = 0; i <= MAX_G; i++) for (let j = 0; j <= MAX_G; j++) { const v = ph[i] * pa[j]; tot += v; cells.push([i, j, v]); }
  const res = [0, 0, 0];
  const scores = [];
  for (const [i, j, v0] of cells) {
    const v = v0 / tot;
    const fh = i + score[0], fa = j + score[1];
    res[fh > fa ? 0 : fh === fa ? 1 : 2] += v;
    if (i <= 6 && j <= 6) scores.push({ skor: `${fh}-${fa}`, olasılık: v });
  }
  scores.sort((a, b) => b.olasılık - a.olasılık);
  const noGoal = (ph[0] * pa[0]) / tot;
  const eh = lamH * rem * mh, ea = lamA * rem * ma;
  // Sonraki gol: iki bağımsız Poisson süreçte ilk golün ev sahibinden gelme payı eh/(eh+ea); hiç gol olmama olasılığı ayrı.
  const anyGoal = 1 - noGoal, share = eh + ea > 0 ? eh / (eh + ea) : 0.5;
  return { p: res, skor_ilk3: scores.slice(0, 3), skor_dağılımı: scores.slice(0, 10), kalan_sürede_gol: anyGoal, kalan_gol_beklentisi: [eh, ea],
    sonraki_gol: [anyGoal * share, noGoal, anyGoal * (1 - share)] };
}
