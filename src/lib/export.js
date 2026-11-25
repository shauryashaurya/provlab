// Saves the graph as a standalone SVG or PNG with its computed styles inlined
const PROPS = ['fill', 'fill-opacity', 'stroke', 'stroke-width', 'stroke-dasharray', 'stroke-opacity', 'opacity', 'font-family', 'font-size', 'font-weight', 'paint-order', 'text-anchor'];

export function svgMarkup(svg, viewport, b) {
  const clone = svg.cloneNode(true);
  const from = svg.querySelectorAll('*'), to = clone.querySelectorAll('*');
  from.forEach((el, i) => {
    const cs = getComputedStyle(el);
    to[i].setAttribute('style', PROPS.map(p => `${p}:${cs.getPropertyValue(p)}`).join(';'));
  });
  clone.querySelector('.viewport').removeAttribute('transform');
  clone.querySelectorAll('.hit, title').forEach(x => x.remove());
  const w = Math.ceil(b.x1 - b.x0), h = Math.ceil(b.y1 - b.y0);
  clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
  clone.setAttribute('viewBox', `${b.x0} ${b.y0} ${w} ${h}`);
  clone.setAttribute('width', w);
  clone.setAttribute('height', h);
  clone.removeAttribute('class');
  clone.removeAttribute('style');
  const bg = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
  for (const [k, v] of Object.entries({ x: b.x0, y: b.y0, width: w, height: h, fill: '#ffffff' })) bg.setAttribute(k, v);
  clone.insertBefore(bg, clone.firstChild);
  return { text: new XMLSerializer().serializeToString(clone), w, h };
}

function save(blob, name) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

export const saveSvg = (m, name) => save(new Blob([m.text], { type: 'image/svg+xml' }), name + '.svg');

export function savePng(m, name) {
  const scale = Math.min(3, 8000 / Math.max(m.w, m.h));
  return new Promise((done, fail) => {
    const img = new Image();
    img.onload = () => {
      const c = document.createElement('canvas');
      c.width = Math.round(m.w * scale);
      c.height = Math.round(m.h * scale);
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
      c.toBlob(b => { save(b, name + '.png'); done(); }, 'image/png');
    };
    img.onerror = () => fail(new Error('Could not render the PNG'));
    img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(m.text);
  });
}
