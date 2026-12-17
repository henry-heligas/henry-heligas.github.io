// The home page's cover (index.html, and the site's preview card, build/og-cards.html): Chicago's residents and jobs per
// hectare, both yellow and added, over the near-invisible ground of assets/ground.js, on a dark panel. The ground fades
// out at the frame's edges and the lake is a blue that fades away from the shore, so the map has no border.
// root: the path from the page to the site's root ('' or '../').
window.drawCover = function (svg, root) {
  // the frame: Chicago in EPSG:3435 (Illinois East, US survey feet) in units of 100 ft, y down, from x 1,090,093.53 and
  // y 1,953,023.76 (its top left), 1,178 by 1,446 units; build/cover's views and assets/ground.js share it
  const F = [-10, -10, 1178, 1446], [X, Y, W, H] = F, box = `x="${X}" y="${Y}" width="${W}" height="${H}"`;

  // the edges: the ground fades over its last D units (9,000 ft) at each side of the frame, eased (smoothstep)
  const D = 90, ease = [[0, 0], [.25, .16], [.5, .5], [.75, .84], [1, 1]];
  const fade = (id, size, dir) => {
    const stops = ease.map(([t, o]) => [t * D / size, o]).concat(ease.slice().reverse().map(([t, o]) => [1 - t * D / size, o]));
    return `<linearGradient id="${id}-g" ${dir}>` +
      stops.map(([at, o]) => `<stop offset="${at.toFixed(4)}" stop-color="#fff" stop-opacity="${o}"/>`).join('') +
      `</linearGradient><mask id="${id}" maskUnits="userSpaceOnUse" ${box}><rect ${box} fill="url(#${id}-g)"/></mask>`;
  };

  // the lake: the land, blurred by S units (4,000 ft) and doubled in strength, in the lake's blue, so the shore reads
  // full and the blue is gone some 8,000 ft out; the land is drawn over it in the panel's colour
  const S = 40, LAKE = '#1a2330';
  const shore = `<filter id="cv-shore" filterUnits="userSpaceOnUse" ${box} color-interpolation-filters="sRGB">` +
    `<feGaussianBlur in="SourceAlpha" stdDeviation="${S}" result="b"/>` +
    `<feComponentTransfer in="b" result="a"><feFuncA type="linear" slope="2"/></feComponentTransfer>` +
    `<feFlood flood-color="${LAKE}" result="f"/><feComposite in="f" in2="a" operator="in"/></filter>`;

  // the heat may only add yellow: the figure's ramps have no blue, so red and green less blue keep every value, and drop
  // the grey of the figure's paper that the browser lets through at the edge of the cut (a line around the map)
  const yellow = `<filter id="cv-yellow" color-interpolation-filters="sRGB">` +
    `<feColorMatrix type="matrix" values="1 0 -1 0 0  0 1 -1 0 0  0 0 0 0 0  0 0 0 1 0"/></filter>`;

  const G = window.CHICAGO_GROUND, ground = G ? `<g class="ground" mask="url(#cv-fx)"><g mask="url(#cv-fy)">` +
    `<path d="${G.land}" fill-rule="evenodd" filter="url(#cv-shore)"/><path class="gl" d="${G.land}"/>` +
    `<path class="gu" d="${G.urban}"/><path class="gg" d="${G.green}"/><path class="gi" d="${G.inland}"/>` +
    `<path class="gr" d="${G.rivers}"/></g></g>` : '';

  // the two views of the drw figure (build/cover), each on black: cropped from the figure to its view's image and added
  // (plus-lighter), so the city glows where people live or work. A view's window is the frame at 1:100,000, so its image
  // covers the frame exactly. Cropped 1.5 mm inside the view's 0.18 mm neat line and placed the same distance in, so
  // nothing moves; the grids are zero that close to the frame.
  const HEAT = { href: root + 'build/cover/drawings/issued/M29/sheets/F-01.svg', w: 731.11, h: 496.25,
    views: [[4, 8.36, 359.06, 440.74], [368.06, 8.36, 359.06, 440.74]] };
  const e = 1.5, k = W / HEAT.views[0][2];  // mm cut in, and cover units per figure mm
  const heat = HEAT.views.map(([x, y, w, h]) => `<g class="heat" filter="url(#cv-yellow)">` +
    `<svg x="${X + e * k}" y="${Y + e * k}" width="${W - 2 * e * k}" height="${H - 2 * e * k}" ` +
    `viewBox="${x + e} ${y + e} ${w - 2 * e} ${h - 2 * e}" preserveAspectRatio="none">` +
    `<image href="${HEAT.href}" width="${HEAT.w}" height="${HEAT.h}"/></svg></g>`).join('');

  // the panel's edge is crisp: a half-covered edge pixel rounds a step darker than the dark page and draws a line
  svg.setAttribute('viewBox', F.join(' '));
  svg.innerHTML = `<defs>${fade('cv-fx', W, '')}${fade('cv-fy', H, 'x2="0" y2="1"')}${shore}${yellow}</defs>` +
    `<rect class="panel" ${box} shape-rendering="crispEdges"/>` + ground + heat;
};
