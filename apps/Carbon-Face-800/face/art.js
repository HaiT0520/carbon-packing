// Coordinates use a 1000 × 560 design area. Eye geometry is local, positive x points inward.
const themes = [
  ['湖蓝','#fff7f1','#f8f6ff','#d8d2f2','#a69ecb','#242744','#142350','#235bb9','#51eaf7','#c4ffff','#8493cc'],
  ['琥珀','#fff6e6','#f2c9b0','#cd9276','#975b4f','#492831','#482339','#ae5831','#ffbf56','#fff4ab','#a76759'],
  ['樱粉','#fff0f5','#ffdeeb','#ffa8c8','#db6a99','#482344','#471875','#a041b2','#ff87c7','#ffe2e0','#d276a1'],
  ['薄荷','#07142e','#384979','#1a2953','#0a1433','#101e3d','#092341','#00877f','#28efcd','#bbfff3','#43f7df']
].map(([name,base,hair,shade,edge,ink,deep,mid,glow,light,brow]) =>
  ({name,base,hair,shade,edge,ink,deep,mid,glow,light,brow}));

function defs(p) {
  return `<defs>
  <linearGradient id="bang" x2="0.22" y2="1">
    <stop stop-color="${p.shade}"/><stop offset=".52" stop-color="${p.hair}"/>
    <stop offset="1" stop-color="${p.shade}"/></linearGradient>
  <linearGradient id="iris" x2="0" y2="1">
    <stop stop-color="${p.deep}"/><stop offset=".4" stop-color="${p.mid}"/>
    <stop offset=".88" stop-color="${p.glow}"/><stop offset="1" stop-color="${p.light}"/></linearGradient>
  <linearGradient id="white" x2="0" y2="1">
    <stop stop-color="${p.edge}"/><stop offset=".58" stop-color="#fffafa"/><stop offset="1" stop-color="#fff"/></linearGradient>
  <radialGradient id="cheek">
    <stop stop-color="#ff8695" stop-opacity=".4"/><stop offset="1" stop-color="#ff8997" stop-opacity="0"/></radialGradient>
  <radialGradient id="shine"><stop stop-color="white"/><stop offset="1" stop-color="${p.glow}" stop-opacity="0"/></radialGradient>
  <path id="star" d="M0 -21 Q2 -3 16 0 Q2 3 0 21 Q-2 3 -16 0 Q-2 -3 0 -21Z"/>
  </defs>`;
}

const charms = [
  `<g stroke="#864b2d" stroke-width="3.5" stroke-linejoin="round">
    <path fill="#dfa254" d="M-43 -21L0 0V47L-43 24Z"/>
    <path fill="#be793b" d="M0 0L43 -21V24L0 47Z"/>
    <path fill="#ffce7c" d="M-43 -21L0 -44L43 -21L0 1Z"/>
    <path fill="#fff0ce" stroke="none" d="M-27 -27L-15 -34L28 -11L28 3L16 10V-5Z"/>
    <path fill="white" stroke="none" d="M22 28C-1 16 16 7 22 14C28 0 44 8 22 28"/></g>`,
  `<g stroke="#8c4d30" stroke-width="4"><path fill="#df9237" d="M-45 2a40 30 0 0 1 80 0v12a40 29 0 0 1-80 0Z"/>
    <ellipse fill="#ffda81" cx="-5" cy="0" rx="40" ry="29"/><ellipse fill="#fff0cc" cx="-5" cy="0" rx="25" ry="16"/>
    <ellipse fill="#a6694a" cx="-6" cy="3" rx="18" ry="10" stroke="none"/>
    <path fill="#ffd46b" d="M-4 29Q26 9 48 28V9Q28 -7 6 11Z"/></g>`,
  `<g transform="rotate(28)" stroke="#98345d" stroke-width="4"><path fill="#fff9ee" d="M-30 -17L-12 -34H12L30 -17V45H-30Z"/>
    <circle cy="-20" r="6" fill="#f2699e"/><path stroke-linecap="round" d="M0 -20C-20 -64 25 -64 0 -20" fill="none"/>
    <path d="M0 29C-38 5 -11 -8 0 6C11 -8 38 5 0 29" fill="#ff689c" stroke="none"/></g>`,
  [-1,1,0].map(i=>`<g transform="translate(${i*23} ${i?19:-19})"><circle r="22" fill="#12c9ba" stroke="#126776" stroke-width="5"/>
    <circle r="19" stroke="#caffff" stroke-width="2" fill="none"/><path d="M-12 0Q-10 -11 1 -12" stroke="white" stroke-width="6" stroke-linecap="round" fill="none"/></g>`).join('')
];


// The source art is 1254 square. The animator moves separate drawn cels;
// the open eye is split into a fixed lash, a sclera and a moving iris.
const R=1254, U=1000/R;
const plate=(name,path,id)=>`<clipPath id="${id}"><path d="${path}"/></clipPath><use href="#${name}" clip-path="url(#${id})"/>`;
function tintHair(i){
  const ramp=[[],['.24 .48 .72 .87 1','.11 .23 .42 .62 .86','.09 .19 .28 .46 .72'],
    ['.44 .67 .95 1 1','.09 .28 .41 .63 .85','.29 .49 .61 .77 .91'],
    ['.007 .02 .05 .09 .23','.02 .05 .09 .15 .28','.07 .13 .22 .32 .49']][i];
  return i?`<filter id="tone" color-interpolation-filters="sRGB">
    <feColorMatrix values="1 0 0 0 0 0 1 0 0 0 0 0 1 0 0 -21 0 21 1 0" result="select"/>
    <feComponentTransfer in="SourceGraphic" result="paint">
      ${ramp.map((a,k)=>`<feFunc${'RGB'[k]} type="table" tableValues="${a}"/>`).join('')}
    </feComponentTransfer>
    <feComposite in="paint" in2="select" operator="in"/>
    <feComposite in2="SourceGraphic" operator="over"/>
  </filter>`:'';
}
function celEye(i) {
  const left=i===1, name=left?'L':'R',cx=left?370:904;
  const eyePath=left?'M104 564Q197 559 242 478Q177 516 130 499Q211 507 252 451Q224 451 208 411Q242 446 297 417L297 398Q334 354 455 408L527 565L478 698L306 710L207 676L179 616L159 571Z':
    'M1168 566Q1080 542 1044 498Q1091 521 1138 497Q1048 503 1026 449Q1062 435 1068 404L963 435L975 397L834 395L757 566L785 685L1010 708L1065 653L1102 575Z';
  const aperture=left?'M202 586C206 490 365 382 496 560Q504 610 455 672C350 682 235 733 203 586Z':
    'M1067 586C1063 490 904 382 776 560Q767 610 813 672C918 682 1032 733 1067 586Z';
  const blink=left?'M163 552L359 506L527 583L507 659L166 651Z':'M1109 542L945 507L753 572L778 654L1109 651Z';
  const color=dark?'#64ffed':p.ink;
  return `<g id="eye${i}">
    <g transform="scale(${U})">
      <clipPath id="lid${name}"><path class="reveal"/></clipPath>
      <g class="open" clip-path="url(#lid${name})">
        <g class="source">${plate('original',eyePath,'eyeArt'+name)}</g>
        <clipPath id="window${name}"><path d="${aperture}"/></clipPath>
        <g clip-path="url(#window${name})">
          <path d="${aperture}" fill="url(#white)" class="sclera"/>
          <g class="iris">
            <clipPath id="iris${name}"><ellipse cx="${cx}" cy="580" rx="107" ry="120"/></clipPath>
            <use href="#original" clip-path="url(#iris${name})"/>
            ${cfg.theme===2?`<use href="#star" transform="translate(${cx} 558) scale(2.1)" fill="#fffed2"/>`:''}
          </g>
        </g>
      </g>
      <g class="closed">${plate('closedArt',blink,'blink'+name)}</g>
      <g transform="translate(${cx} 570) scale(${i} 1)">
        <polyline class="joy" points="-150,-116 150,0 -150,116" fill="none"
          stroke="${color}" stroke-width="24" stroke-linecap="round" stroke-linejoin="round"/>
        <path class="lidline" transform="translate(0 -570)" fill="${color}"/>
        <g class="tear"><path d="M-121 80Q-166 149 -123 150Q-79 145 -121 80" fill="#99dcffc9" stroke="#649de5" stroke-width="3"/><ellipse cx="-129" cy="132" rx="6" ry="9" fill="white"/></g>
      </g>
    </g></g>`;
}
