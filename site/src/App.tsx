import React, { useEffect, useRef } from 'react';
import memo from './photos/memo.png';
import gate from './photos/gate.png';

const REPO = 'https://github.com/harshwardhan-kp/kaya_in';

/* All figures below are read from the committed alpha run (python -m foreman run alpha --fresh) and the README. */
const bids = [
    { vendor: 'Calder', base: 544500, gaps: 0, total: 544500, note: 'Carries escalation and no liquidated damages', out: false },
    { vendor: 'Northgrid', base: 477500, gaps: 0, total: 477500, note: 'Out: 50 kA against a 65 kA spec, validity expired', out: true },
    { vendor: 'Voltara', base: 468500, gaps: 46500, total: 515000, note: 'Recommended', out: false },
];
const gaps = [
    { name: 'Freight to site', value: 22500 },
    { name: 'Site commissioning', value: 19250 },
    { name: 'Operator training', value: 4750 },
];
const MAXV = 544500;

const specialists = [
    { n: '01', id: 'vendor_prequal', job: 'Pass, flag or fail each vendor. No evidence means unknown, never pass.' },
    { n: '02', id: 'spec_compliance', job: 'Line by line against the spec: comply, deviate, missing or unclear.' },
    { n: '03', id: 'bid_leveling', job: 'One scope list across every bid. Gaps priced only from the other bids.' },
    { n: '04', id: 'lead_time', job: 'p10, p50 and p90 from purchase history. Refuses on fewer than six records.' },
    { n: '05', id: 'delivery_risk', job: 'Chance each PO lands after its need-on-site date, from the vendor\u2019s own slip.' },
    { n: '06', id: 'product_discovery', job: 'Equivalents from your catalogue, with every shortfall spelled out.' },
    { n: '07', id: 'schedule_risk', job: 'Which late POs actually move the project end date.', solo: true },
    { n: '08', id: 'vendor_discovery', job: 'Real companies from fetched web pages, with verbatim quotes. Leads, not verified suppliers.', solo: true },
];

const fmt = (n: number) => n.toLocaleString('en-US');
const DAY = 86400000;
const t = (d: string) => Date.parse(d + 'T00:00:00Z');
const AX0 = t('2027-07-01');
const AX1 = t('2027-11-05');
const pos = (d: string) => ((t(d) - AX0) / (AX1 - AX0)) * 100;

function useReveal() {
    const root = useRef<HTMLDivElement>(null);
    useEffect(() => {
        const el = root.current;
        if (!el || typeof IntersectionObserver === 'undefined') return;
        const items = Array.from(el.querySelectorAll<HTMLElement>('[data-reveal]'));
        const io = new IntersectionObserver((entries) => {
            entries.forEach((e) => {
                if (e.isIntersecting) { e.target.classList.remove('fm-hide'); io.unobserve(e.target); }
            });
        }, { threshold: 0.18 });
        items.forEach((it) => {
            if (it.getBoundingClientRect().top > window.innerHeight * 0.92) { it.classList.add('fm-hide'); io.observe(it); }
        });
        return () => io.disconnect();
    }, []);
    return root;
}

function Glyph({ size = 22 }: { size?: number }) {
    return <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true"><path fill="#ff8a2a" d="M12 2 22 9v13h-6v-8h-8v8H2V9z" /></svg>;
}

export function App() {
    const root = useReveal();
    const p10 = pos('2027-07-14'), p50 = pos('2027-09-04'), p90 = pos('2027-10-26'), need = pos('2027-09-15');
    return <div className="fm" ref={root}>
        <header className="fm-nav">
            <a className="fm-brand" href="#top" aria-label="Foreman"><Glyph /><span>FORE<b>MAN</b></span></a>
            <nav aria-label="Sections">
                <a href="#leveling">Leveling</a>
                <a href="#delivery">Delivery</a>
                <a href="#gate">Gate</a>
                <a href="#suite">Suite</a>
                <a href="#honest">Limits</a>
                <a className="fm-pill" href={REPO} target="_blank" rel="noreferrer">GitHub</a>
            </nav>
        </header>

        <section className="fm-hero" id="top">
            <p className="fm-eyebrow">Vertical agents for Amber</p>
            <h1>Procurement agents{" "}<br />that show their work.</h1>
            <p className="fm-lede">Eight specialists read the bids, check the spec and price the gaps. Every claim cites a document and a line. When they are not sure, a person decides.</p>
            <div className="fm-cta">
                <a className="fm-btn fm-btn-pri" href="#leveling">See the run</a>
                <a className="fm-btn" href={REPO} target="_blank" rel="noreferrer">View the code</a>
            </div>
            <figure className="fm-shot fm-hero-shot">
                <img src={memo} alt="Foreman award memo: Recommend Voltara at 515,000 leveled, budget 560,000, quoted lead 38 weeks, history p50 and p90 of 38.7 and 46.2 weeks, confidence 60." />
            </figure>
            <p className="fm-cap">The award memo from a real run on synthetic data. Run it yourself with one command.</p>
        </section>

        <section className="fm-strip" aria-label="At a glance">
            <div><strong>8</strong><span>specialists</span></div>
            <div><strong>40 ms</strong><span>per full workflow</span></div>
            <div><strong>$0</strong><span>per run, no model needed</span></div>
            <div><strong>62</strong><span>tests passing</span></div>
        </section>

        <section className="fm-sec" id="leveling">
            <p className="fm-eyebrow" data-reveal>Bid leveling</p>
            <h2 data-reveal>The cheapest number is rarely the cheapest bid.</h2>
            <p className="fm-p" data-reveal>Voltara quotes 468,500 but leaves out freight and commissioning, and never mentions training. Foreman prices each gap using only the other bids&rsquo; own numbers. Voltara levels to 515,000 and still wins.</p>
            <div className="fm-bars" data-reveal>
                {bids.map((b) => <div className={'fm-bar-row' + (b.out ? ' is-out' : '')} key={b.vendor}>
                    <div className="fm-bar-label"><span>{b.vendor}</span>{b.out && <em>Out</em>}{b.vendor === 'Voltara' && <em className="is-pick">Recommended</em>}</div>
                    <div className="fm-bar-track">
                        <div className="fm-bar-base" style={{ width: (b.base / MAXV) * 100 + '%' }} />
                        {b.gaps > 0 && <div className="fm-bar-gap" style={{ left: (b.base / MAXV) * 100 + '%', width: (b.gaps / MAXV) * 100 + '%' }} />}
                    </div>
                    <div className="fm-bar-val">{fmt(b.total)}<small>{b.gaps > 0 ? 'leveled' : 'as quoted'}</small></div>
                    <p className="fm-bar-note">{b.note}</p>
                </div>)}
            </div>
            <ul className="fm-gaps" data-reveal>
                {gaps.map((g) => <li key={g.name}><span>{g.name}</span><b>+{fmt(g.value)}</b></li>)}
                <li className="fm-gaps-sum"><span>Added to Voltara&rsquo;s quote</span><b>+{fmt(gaps.reduce((a, g) => a + g.value, 0))}</b></li>
            </ul>
        </section>

        <section className="fm-sec fm-dark2" id="evidence">
            <div className="fm-split">
                <div className="fm-split-text">
                    <p className="fm-eyebrow" data-reveal>Evidence</p>
                    <h2 data-reveal>No source, no claim.</h2>
                    <p className="fm-p" data-reveal>Every finding carries the document, the line and the quoted text. The schema layer withholds a finding with no source and forces a human handoff. Missing evidence is shown as missing, not assumed.</p>
                </div>
                <div className="fm-find" data-reveal>
                    <div className="fm-find-top"><span className="fm-tag">GAP-VOL-S5</span><span className="fm-conf">confidence 0.9</span></div>
                    <p className="fm-find-claim">Voltara excludes site commissioning (S5)</p>
                    <div className="fm-find-src">
                        <span>bids/Voltara.txt &middot; line 16</span>
                        <q>- Field testing and commissioning by others</q>
                    </div>
                </div>
            </div>
        </section>

        <section className="fm-sec fm-bleed" id="delivery">
            <p className="fm-eyebrow" data-reveal>Delivery risk</p>
            <h2 data-reveal>It checks the history, not the promise.</h2>
            <p className="fm-p" data-reveal>The quote says 38 weeks. Voltara&rsquo;s own past orders say 38.7 typically and 46.2 at p90. That lands on 2027-10-26, about six weeks after the need-by date. The award itself carries a 75% chance of arriving late.</p>
            <div className="fm-tl" data-reveal aria-label="Delivery date range from purchase history against the need-by date">
                <div className="fm-tl-track">
                    <div className="fm-tl-range" style={{ left: p10 + '%', width: p90 - p10 + '%' }} />
                    <div className="fm-tl-dot" style={{ left: p50 + '%' }} />
                    <div className="fm-tl-need" style={{ left: need + '%' }}><span>Need by<br />2027-09-15</span></div>
                    <div className="fm-tl-end" style={{ left: p90 + '%' }} />
                </div>
                <div className="fm-tl-labels">
                    <div style={{ left: p10 + '%' }}><b>p10</b>07-14</div>
                    <div style={{ left: p50 + '%' }}><b>p50</b>09-04</div>
                    <div style={{ left: p90 + '%' }}><b>p90</b>10-26</div>
                </div>
            </div>
            <div className="fm-late" data-reveal>
                <div><strong>75%</strong><span>chance the award arrives after 2027-09-15</span></div>
                <div><strong>46.2 wk</strong><span>p90 lead time from the vendor&rsquo;s history</span></div>
            </div>
        </section>

        <section className="fm-sec fm-dark2" id="gate">
            <div className="fm-split fm-split-rev">
                <figure className="fm-shot fm-gate-shot" data-reveal>
                    <img src={gate} alt="Dashboard card: Approve awarding to Voltara? The award cannot be undone, so Foreman stops here and waits for you. Approve and Reject buttons." />
                </figure>
                <div className="fm-split-text">
                    <p className="fm-eyebrow" data-reveal>Human gate</p>
                    <h2 data-reveal>Then it stops.</h2>
                    <p className="fm-p" data-reveal>An award cannot be undone, so a person decides. Approving only drafts the notice. Foreman never sends anything itself.</p>
                    <p className="fm-p" data-reveal>Each step stores a hash of its inputs. Crash the conductor after leveling and it resumes, skipping finished steps. Nothing runs twice. Every action is logged.</p>
                    <pre className="fm-code fm-code-s" aria-label="Crash and resume commands"><code>{`python -m foreman run alpha --fresh \\
  --crash-after leveling
python -m foreman run alpha`}</code></pre>
                </div>
            </div>
        </section>

        <section className="fm-sec" id="suite">
            <p className="fm-eyebrow" data-reveal>The suite</p>
            <h2 data-reveal>Eight specialists. One envelope.</h2>
            <p className="fm-p" data-reveal>Six run as one workflow and hand work to each other. Two more stand alone. All of them return the same structured result, so another agent can call any of them over MCP or HTTP.</p>
            <div className="fm-grid" data-reveal>
                {specialists.map((s) => <div className="fm-card" key={s.id}>
                    <div className="fm-card-top"><span>{s.n}</span>{s.solo && <em>Standalone</em>}</div>
                    <code>{s.id}</code>
                    <p>{s.job}</p>
                </div>)}
            </div>
            <div className="fm-two fm-two-top" data-reveal>
                <pre className="fm-code" aria-label="MCP client configuration"><code>{`{"mcpServers": {"foreman": {
  "command": "python",
  "args": ["-m", "foreman", "mcp"]
}}}`}</code></pre>
                <div>
                    <h3>Callable by any agent</h3>
                    <p>An MCP server over stdio, checked against the official MCP Python SDK client. Every tool takes structured input and carries a confidence score and a handoff flag. It runs offline, with no network and no API key.</p>
                </div>
            </div>
        </section>

        <section className="fm-sec fm-dark2" id="honest">
            <p className="fm-eyebrow" data-reveal>Honest limits</p>
            <h2 data-reveal>Where it is weak, it says so.</h2>
            <p className="fm-p" data-reveal>We ran the checks on real public documents the rules had never seen, once, with no tuning afterwards. These are the results.</p>
            <div className="fm-late fm-weak" data-reveal>
                <div><strong>7 of 23</strong><span>spec items status-correct on the first held-out set; 11 of 23 on a second</span></div>
                <div><strong>15 of 27</strong><span>bid scope items correct on second-set held-out quotes (41 of 54 on dev)</span></div>
            </div>
            <p className="fm-p" data-reveal>The bid rules do not transfer to a new quote format yet, and the generic spec matcher marks most requirements unclear or missing, which sends them to a person without answering them. Anything the numbers do not cover goes to a person.</p>
            <ul className="fm-list" data-reveal>
                <li>All sample data is synthetic. Vendors, products and prices are fictional.</li>
                <li>The award notice is a draft. There are no live ERP or email connectors.</li>
                <li>Lead-time ranges are quantiles of the supplied history, not a forecast model.</li>
                <li><code>vendor_discovery</code> produces leads for a person to verify, not a supplier list.</li>
            </ul>
        </section>

        <section className="fm-final" id="run">
            <Glyph size={34} />
            <h2>Run it in a minute.</h2>
            <p>Python 3.10 or newer. Nothing to install.</p>
            <pre className="fm-code fm-code-c" aria-label="Run commands"><code>{`python -m foreman serve
python -m foreman run alpha --fresh`}</code></pre>
            <a className="fm-btn fm-btn-pri" href={REPO} target="_blank" rel="noreferrer">Open the repository</a>
        </section>

        <footer className="fm-foot">
            <span className="fm-brand"><Glyph size={16} /><span>FORE<b>MAN</b></span></span>
            <span>Kaya AI Grand Challenge &middot; Track 03: Vertical Agents</span>
        </footer>
    </div>;
}
