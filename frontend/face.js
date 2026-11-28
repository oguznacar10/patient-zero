/* Patient face: an SVG avatar whose expression follows the patient's emotion and whose mouth moves while speaking. */
const LOOKS = {
  gerd_brandl: {skin: '#e9b99a', hair: '#8d8d8d', style: 'short', shirt: '#2563eb', beard: true},
  sabine_hoffmann: {skin: '#f1c7a8', hair: '#b7a99a', style: 'bob', shirt: '#9333ea', glasses: true},
  lukas_meier: {skin: '#f3cfb3', hair: '#5b3a1e', style: 'messy', shirt: '#0ea5e9'},
  helga_wimmer: {skin: '#efc6a9', hair: '#cbd5e1', style: 'bun', shirt: '#be185d', glasses: true},
  jonas_becker: {skin: '#e8bf9f', hair: '#2b1d14', style: 'short', shirt: '#059669', glasses: true},
  tobias_huber: {skin: '#f0c4a2', hair: '#a5672c', style: 'short', shirt: '#f59e0b'},
  claudia_wagner: {skin: '#e2ad8c', hair: '#3b2416', style: 'long', shirt: '#334155'},
  markus_vogel: {skin: '#d9a07c', hair: '#3f3f46', style: 'short', shirt: '#ea580c', beard: true},
};
const EXPR = { // brow tilt (+ inner up), eye openness, mouth curve (+ smile), extras
  calm: [0, 1, 4], relieved: [2, .85, 7], anxious: [5, 1.15, -2, 'sweat'], scared: [8, 1.35, -3, 'sweat', 'open'],
  annoyed: [-5, .8, -3], angry: [-10, .72, -7, 'flush', 'open'], sad: [7, .75, -6, 'tears'],
  embarrassed: [3, .85, 1, 'blush'], guarded: [-2, .8, -1, 'narrow'],
};
function lookFor(c) {
  if (LOOKS[c.id]) return LOOKS[c.id];
  const h = [...(c.id || 'x')].reduce((a, ch) => a + ch.charCodeAt(0), 0);
  const skins = ['#f3cfb3', '#e9b99a', '#d9a07c', '#b9825f', '#8d5a3b'], hairs = ['#2b1d14', '#5b3a1e', '#a5672c', '#3f3f46'];
  const old = (c.age || 40) >= 60;
  return {skin: skins[h % 5], hair: old ? '#d4d4d8' : hairs[h % 4], style: c.sex === 'female' ? (h % 2 ? 'long' : 'bob') : 'short', shirt: ['#2563eb', '#059669', '#9333ea', '#ea580c'][h % 4]};
}
function faceSVG(c, emotion = 'calm', cls = '') {
  const L = lookFor(c), [tilt, eye, curve, ...x] = EXPR[emotion] || EXPR.calm;
  const has = k => x.includes(k), wrinkles = (c.age || 40) >= 60;
  const hairBack = {long: `<path d="M38 100 Q36 30 100 28 Q164 30 162 100 L166 175 Q100 190 34 175 Z" fill="${L.hair}"/>`,
    bob: `<path d="M40 105 Q38 32 100 30 Q162 32 160 105 L158 140 Q150 120 145 104 L55 104 Q50 120 42 140 Z" fill="${L.hair}"/>`}[L.style] || '';
  const hairTop = {short: `<path d="M44 92 Q42 36 100 34 Q158 36 156 92 Q150 62 128 56 Q100 66 72 56 Q50 62 44 92 Z" fill="${L.hair}"/>`,
    messy: `<path d="M42 95 Q36 32 100 30 Q166 32 158 95 Q156 60 140 60 L132 48 L120 60 L104 46 L92 60 L76 48 L68 62 Q48 62 42 95 Z" fill="${L.hair}"/>`,
    bun: `<circle cx="100" cy="30" r="18" fill="${L.hair}"/><path d="M44 96 Q42 40 100 38 Q158 40 156 96 Q140 58 100 56 Q60 58 44 96 Z" fill="${L.hair}"/>`,
    long: `<path d="M44 100 Q42 38 100 36 Q158 38 156 100 Q148 60 112 54 Q84 70 44 100 Z" fill="${L.hair}"/>`,
    bob: `<path d="M44 98 Q42 38 100 36 Q158 38 156 98 Q140 58 100 58 Q60 58 44 98 Z" fill="${L.hair}"/>`}[L.style];
  const ey = 6 * eye, by = 82 - (eye - 1) * 8;
  const brow = (o, i) => `<path d="M${o} ${by} Q${(o + i) / 2} ${by - 4} ${i} ${by - tilt}" stroke="${L.hair === '#cbd5e1' || L.hair === '#d4d4d8' ? '#9ca3af' : L.hair}" stroke-width="5" stroke-linecap="round" fill="none"/>`;
  const mw = has('narrow') ? 12 : 18, my = 142;
  return `<svg viewBox="0 0 200 200" class="face ${cls}" data-emo="${emotion}">
    ${hairBack}
    <path d="M58 168 Q100 150 142 168 L160 200 L40 200 Z" fill="${L.shirt}"/><rect x="86" y="150" width="28" height="22" fill="${L.skin}"/>
    <ellipse cx="44" cy="108" rx="9" ry="13" fill="${L.skin}"/><ellipse cx="156" cy="108" rx="9" ry="13" fill="${L.skin}"/>
    <ellipse cx="100" cy="104" rx="56" ry="64" fill="${L.skin}"/>
    ${hairTop}
    ${L.beard ? `<path d="M50 118 Q56 168 100 172 Q144 168 150 118 Q140 150 100 152 Q60 150 50 118 Z" fill="${L.hair}" opacity=".55"/>` : ''}
    ${wrinkles ? `<path d="M80 66 Q100 62 120 66 M84 72 Q100 69 116 72" stroke="#00000022" stroke-width="2" fill="none"/>` : ''}
    <g class="eyes"><ellipse cx="78" cy="100" rx="10" ry="${ey}" fill="#fff"/><ellipse cx="122" cy="100" rx="10" ry="${ey}" fill="#fff"/>
      <circle cx="78" cy="100.5" r="${Math.min(5, ey)}" fill="#1f2937"/><circle cx="122" cy="100.5" r="${Math.min(5, ey)}" fill="#1f2937"/></g>
    ${L.glasses ? `<g stroke="#334155" stroke-width="3" fill="none"><circle cx="78" cy="100" r="15"/><circle cx="122" cy="100" r="15"/><path d="M93 100 L107 100"/></g>` : ''}
    ${brow(64, 92)}${brow(136, 108)}
    <path d="M100 106 Q96 122 92 126 Q100 130 108 126" stroke="#00000033" stroke-width="3" fill="none" stroke-linecap="round"/>
    ${has('flush') ? `<ellipse cx="70" cy="124" rx="13" ry="8" fill="#ef4444" opacity=".45"/><ellipse cx="130" cy="124" rx="13" ry="8" fill="#ef4444" opacity=".45"/>` : ''}
    ${has('blush') ? `<ellipse cx="70" cy="124" rx="12" ry="7" fill="#f472b6" opacity=".45"/><ellipse cx="130" cy="124" rx="12" ry="7" fill="#f472b6" opacity=".45"/>` : ''}
    ${has('tears') ? `<path class="tear" d="M70 110 Q66 122 70 126 Q74 122 70 110 Z" fill="#60a5fa"/>` : ''}
    ${has('sweat') ? `<path d="M146 70 Q140 82 146 86 Q152 82 146 70 Z" fill="#7dd3fc"/>` : ''}
    <g class="mouth"><path class="lips" d="M${100 - mw} ${my} Q100 ${my + curve * 2.2} ${100 + mw} ${my}" stroke="#9f1239" stroke-width="4" fill="${has('open') ? '#7f1d1d' : 'none'}" stroke-linecap="round"/>
      <ellipse class="talk" cx="100" cy="${my + 2}" rx="${mw - 6}" ry="6" fill="#7f1d1d"/></g>
  </svg>`;
}
