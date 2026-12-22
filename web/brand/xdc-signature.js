/* XDC Keel - (c) 2026 X Delta Core - XDC-SIG:f501d81bdc237832 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server */
/*!
 * <xdc-signature> · assinatura "Engineering by X Delta Core"
 * (c) 2026 X Delta Core · https://xdeltacore.com
 *
 * Fonte única da assinatura usada no rodapé de todos os sites XDC.
 * Copiar este ficheiro tal como está; não editar nas cópias.
 * Fonte: projetcts/_xdc-signature/xdc-signature.js
 *
 * Uso:
 *   <script src="/xdc-signature.js" defer></script>
 *   <xdc-signature tone="dark">Engineering by X Delta Core</xdc-signature>
 *
 * Atributos
 *   tone    "dark" (fundo escuro) | "light" (fundo claro) | "auto" (segue prefers-color-scheme). Padrão: auto
 *   align   "end" (texto encostado ao símbolo, padrão) | "start"
 *   href    destino do link. Padrão: https://xdeltacore.com/
 *   label   texto do rótulo. Padrão: Engineering by
 *
 * Variáveis CSS (opcionais, no elemento ou num antepassado)
 *   --xdc-ink    cor do logótipo      (padrão: currentColor)
 *   --xdc-muted  cor do rótulo        (padrão: currentColor a 55%)
 *   --xdc-gold   dourado da marca     (padrão conforme tone)
 *   --xdc-size   altura do logótipo por extenso (padrão: 11px); rótulo e símbolo XDC escalam com ela
 *
 * Desenho: rótulo + «X DELTA CORE» em duas linhas, filete vertical e o monograma XDC à direita.
 *
 * O texto dentro da tag é o conteúdo de reserva (sem JS / indexação) e fica oculto
 * quando o componente arranca. O logótipo é desenhado em vetor: não depende de fontes.
 */
(() => {
  if (typeof window === 'undefined' || !window.customElements || customElements.get('xdc-signature')) return;

  // Símbolo X (mesmo desenho do xdc-mark) reduzido à altura das letras, seguido de «DELTA CORE» desenhado.
  const X = '<g class="x" transform="matrix(.146 0 0 .146 -20.73 -23.36)">'
    + '<path d="M153 160H372L498 343L615 493L868 845H645L507 640L393 500Z"/>'
    + '<path d="M642 160H850L627 471L522 338Z"/>'
    + '<path d="M377 520L490 653L363 845H142Z"/></g>';
  const WORD = '<g class="w" transform="translate(160 0)" fill-rule="evenodd">'
    + '<path d="M0 0H46L76 30V70L46 100H0ZM19 19H38.1L57 37.9V62.1L38.1 81H19Z"/>'
    + '<path d="M98 0H162V19H117V40.5H152V59.5H117V81H162V100H98Z"/>'
    + '<path d="M184 0H203V81H244V100H184Z"/>'
    + '<path d="M266 0H336V19H266Z"/><path d="M291.5 26H310.5V100H291.5Z"/>'
    + '<path d="M358 100L388.2 0H411.8L442 100H421.4L400 26.6L378.6 100Z"/>'
    + '<path d="M518 0H566V19H525.9L513 31.9V68.1L525.9 81H566V100H518L494 76V24Z"/>'
    + '<path d="M588 24L612 0H648L672 24V76L648 100H612L588 76ZM607 31.9L619.9 19H640.1L653 31.9V68.1L640.1 81H619.9L607 68.1Z"/>'
    + '<path d="M694 0H750L768 18V40L750 58H713V100H694ZM713 19H742.1L749 25.9V32.1L742.1 39H713Z"/>'
    + '<path d="M723.6 65H748.3L768 100H743.3Z"/>'
    + '<path d="M790 0H854V19H809V40.5H844V59.5H809V81H854V100H790Z"/></g>';

  // Monograma XDC (X e C na cor do texto, D dourado), o mesmo símbolo da marca.
  const MARK = '<svg class="m" viewBox="110 300 790 400" aria-hidden="true" focusable="false"><defs><mask id="xdcm" maskUnits="userSpaceOnUse" x="110" y="300" width="790" height="400"><rect x="110" y="300" width="790" height="400" fill="#fff"/><path d="M300 300H520C634 300 720 390 720 497C720 606 634 690 528 690H300Z" fill="#000"/></mask></defs>'
    + '<g class="mi"><path d="M133 314H248L514 678H395Z"/><path d="M128 678L262 493L320 566L245 678Z"/><path d="M332 410L392 314H500L447 397L387 475Z"/></g>'
    + '<path class="md" d="M500 314H520C625 314 704 395 704 497C704 600 625 672 533 676L472 595H497C556 595 600 552 600 497C600 440 556 397 510 397H447Z"/>'
    + '<path class="mc" d="M830 404A146 146 0 1 0 830 600" fill="none" stroke-width="83" mask="url(#xdcm)"/></svg>';

  const CSS = `
:host{--_gold:var(--xdc-gold,#C9A24E);--_ink:var(--xdc-ink,currentColor);--_h:var(--xdc-size,11px);display:inline-block;vertical-align:middle;line-height:1;-webkit-tap-highlight-color:transparent}
:host([tone=dark]){--_gold:var(--xdc-gold,#E3B45C)}
:host([tone=light]){--_gold:var(--xdc-gold,#9A7532)}
@media (prefers-color-scheme:dark){:host(:not([tone])),:host([tone=auto]){--_gold:var(--xdc-gold,#E3B45C)}}
a{display:inline-flex;align-items:center;gap:16px;padding:6px 2px;color:inherit;text-decoration:none;outline:none;border-radius:6px}
.t{position:relative;display:flex;flex-direction:column;align-items:flex-end;gap:calc(var(--_h) * .7);padding-bottom:1px}
.l{font:600 max(9px,calc(var(--_h) * .82))/1 ui-monospace,'JetBrains Mono','SF Mono',Menlo,Consolas,monospace;letter-spacing:.28em;margin-right:-.28em;text-transform:uppercase;white-space:nowrap;color:var(--xdc-muted,currentColor);opacity:var(--xdc-muted-opacity,.58);transition:opacity .4s ease}
.wm{display:block;height:var(--_h);width:auto;overflow:visible}
.x{fill:var(--_gold)}
.w{fill:var(--_ink);transition:fill .45s ease}
.r{align-self:stretch;width:1px;margin:2px 0;background:linear-gradient(transparent,currentColor 20%,currentColor 80%,transparent);opacity:.2;flex:none;transition:opacity .4s ease}
.m{display:block;height:calc(var(--_h) * 2.7);width:auto;flex:none;overflow:visible;transition:transform .6s cubic-bezier(.2,.8,.2,1)}
.mi{fill:var(--_ink)}.md{fill:var(--_gold)}.mc{stroke:var(--_ink)}
.u{position:absolute;left:0;right:0;bottom:-6px;height:1px;background:linear-gradient(270deg,var(--_gold),transparent);transform:scaleX(0);transform-origin:right;transition:transform .6s cubic-bezier(.2,.8,.2,1)}
a:hover .l,a:focus-visible .l{opacity:.85}
a:hover .w,a:focus-visible .w{fill:var(--_gold)}
a:hover .u,a:focus-visible .u{transform:scaleX(1)}
a:hover .r,a:focus-visible .r{opacity:.4}
a:hover .m,a:focus-visible .m{transform:scale(1.06)}
a:focus-visible{box-shadow:0 0 0 2px var(--_gold);box-shadow:0 0 0 2px color-mix(in srgb,var(--_gold) 55%,transparent)}
:host([align=start]) .t{align-items:flex-start}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
`;

  // Folha construída via CSSOM: funciona com CSP «style-src 'self'» (sem 'unsafe-inline').
  let SHEET = null;
  try { SHEET = new CSSStyleSheet(); SHEET.replaceSync(CSS); } catch (e) { SHEET = null; }

  class XdcSignature extends HTMLElement {
    static get observedAttributes() { return ['href', 'label']; }
    connectedCallback() { this.render(); }
    attributeChangedCallback() { if (this.shadowRoot) this.render(); }
    render() {
      const root = this.shadowRoot || this.attachShadow({ mode: 'open' });
      const href = this.getAttribute('href') || 'https://xdeltacore.com/';
      const label = (this.getAttribute('label') || 'Engineering by').replace(/[<>&"]/g, '');
      if (!this.hasAttribute('translate')) this.setAttribute('translate', 'no');
      const adopt = SHEET && 'adoptedStyleSheets' in root;
      if (adopt) root.adoptedStyleSheets = [SHEET];
      root.innerHTML = (adopt ? '' : `<style>${CSS}</style>`)
        + `<a part="link" href="${href.replace(/"/g, '&quot;')}" target="_blank" rel="noopener" aria-label="${label} X Delta Core" lang="en">`
        + `<span class="t"><span class="l" part="label" aria-hidden="true">${label}</span>`
        + `<svg class="wm" viewBox="0 0 1014 100" aria-hidden="true" focusable="false">${X}${WORD}</svg>`
        + `<span class="u" aria-hidden="true"></span></span>`
        + `<i class="r" aria-hidden="true"></i>${MARK}</a>`;
    }
  }
  customElements.define('xdc-signature', XdcSignature);
})();
