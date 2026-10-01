const { useState, useEffect, useMemo, useCallback } = React;

const TWEAK_DEFAULTS = /*EDITMODE-BEGIN*/{
  "accentColor": "#c2410c",
  "rowDensity": "compact",
  "showTierLines": false,
  "highlightTop10": false
}/*EDITMODE-END*/;

const { PLAYERS } = window.DRAFT_DATA;
const PLAYER_IMAGES = window.PLAYER_IMAGES || {};
const PLAYER_STATS = window.PLAYER_STATS || {};
const POS_FILTERS = ["Overall","QB","RB","WR","TE","OL","DL","EDGE","LB","CB","S"];
const POS_TO_FILTER = { QB:"QB", RB:"RB", WR:"WR", TE:"TE", OT:"OL", IOL:"OL", DT:"DL", EDGE:"EDGE", LB:"LB", CB:"CB", S:"S" };

function getInitials(name) {
  return name.split(' ').map(n => n[0]).join('').slice(0,2).toUpperCase();
}

function getScoreClass(score) {
  if (score >= 75) return 'high';
  if (score >= 60) return 'mid';
  if (score >= 45) return 'low';
  return 'base';
}

function getProjectionLabel(rank) {
  if (rank <= 5) return "Blue-Chip Starter";
  if (rank <= 20) return "Immediate Starter";
  if (rank <= 50) return "Starting Upside";
  if (rank <= 75) return "Early Contributor";
  if (rank <= 90) return "Rotational Contributor";
  return "Developmental Contributor";
}

function getScoutLetter(overall) {
  if (overall >= 97) return "A+";
  if (overall >= 93) return "A";
  if (overall >= 90) return "A-";
  if (overall >= 87) return "B+";
  if (overall >= 83) return "B";
  if (overall >= 80) return "B-";
  if (overall >= 77) return "C+";
  if (overall >= 73) return "C";
  if (overall >= 70) return "C-";
  if (overall >= 67) return "D+";
  if (overall >= 63) return "D";
  if (overall >= 60) return "D-";
  return "F";
}

function RankCell({ rank }) {
  const cls = rank <= 5 ? 'top5' : rank <= 10 ? 'top10' : '';
  return (
    <div className="rank-wrap">
      <span className={`rank-num ${cls}`}>{rank}</span>
    </div>
  );
}

function PlayerAvatar({ name, pos, rank, size = 36 }) {
  const [failedSources, setFailedSources] = React.useState([]);
  const playerImage = PLAYER_IMAGES[name];
  const espnId = playerImage?.espnId || ESPN_IDS[name];
  const grad = POS_GRAD[pos] || ["#1a2535","#64748b"];
  const fontSize = Math.round(size * 0.36);
  const imageSources = Array.from(new Set([
    playerImage?.remoteSrc,
    playerImage?.localSrc,
    espnId ? `https://a.espncdn.com/i/headshots/college-football/players/full/${espnId}.png` : null,
  ].filter(Boolean)));
  const src = imageSources.find(source => !failedSources.includes(source));

  useEffect(() => setFailedSources([]), [name, playerImage?.localSrc, playerImage?.remoteSrc, espnId]);

  const avatarStyle = {
    width: size, height: size,
    borderRadius: Math.round(size * 0.22),
    flexShrink: 0, overflow: 'hidden',
    border: rank <= 10 ? '1.5px solid #9a3412' : '1px solid #142034',
    background: `linear-gradient(135deg, ${grad[0]}, ${grad[1]})`,
    display: 'flex', alignItems: 'center', justifyContent: 'center',
    fontFamily: "'Barlow Condensed', sans-serif",
    fontWeight: 700, fontSize, color: '#fff',
  };

  if (src) {
    return (
      <div style={avatarStyle}>
        <img
          src={src}
          alt={name}
          onError={() => setFailedSources(sources => [...sources, src])}
          style={{ width: '100%', height: '100%', objectFit: 'cover', objectPosition: 'top' }}
        />
      </div>
    );
  }
  return (
    <div style={avatarStyle}>
      {getInitials(name)}
    </div>
  );
}

function PosBadge({ pos }) {
  return <span className={`pos-badge pos-${pos}`}>{pos}</span>;
}

function MovementBadge({ delta }) {
  if (!delta || delta === 0) return null;
  if (delta > 0) return <span className="movement-badge up">▲{delta}</span>;
  return <span className="movement-badge down">▼{Math.abs(delta)}</span>;
}

function ScoutDots({ count }) {
  return (
    <div className="scouts-wrap">
      {[0,1].map(i => <div key={i} className={`scout-dot ${i < count ? '' : 'inactive'}`} />)}
    </div>
  );
}

function TraitBar({ label, value, cls }) {
  return (
    <div className="trait-bar-row">
      <span className="trait-label">{label}</span>
      <div className="trait-track">
        <div className={`trait-fill ${cls}`} style={{width: `${Math.min(100, value)}%`}} />
      </div>
      <span className="trait-score">{value.toFixed(0)}</span>
    </div>
  );
}

function SeasonStats({ player }) {
  const stats = PLAYER_STATS[player.name];
  const tiles = stats?.tiles || [];
  const seasonLabel = stats?.season ? `${stats.season} Season` : "Most Recent Season";
  const teamLabel = stats?.team || player.school;
  const hasRealStats = tiles.some(tile => tile.value !== "--");

  return (
    <div className="season-stats-card">
      <div className="season-stats-header">
        <div>
          <div className="season-stats-eyebrow">{seasonLabel}</div>
          <div className="season-stats-team">{teamLabel}</div>
        </div>
        <div className="season-stats-tag">Latest College Production</div>
      </div>
      {hasRealStats ? (
        <div className="season-stats-grid">
          {tiles.map(({ label, value }) => (
            <div key={label} className="season-stat-tile">
              <div className="season-stat-label">{label}</div>
              <div className="season-stat-value">{value}</div>
            </div>
          ))}
        </div>
      ) : (
        <div className="season-stats-empty">
          ESPN does not expose individual season stat splits for this player&apos;s recent role, so the card keeps the latest season context without inventing box-score data.
        </div>
      )}
    </div>
  );
}

// ESPN college football player IDs — only confirmed from public ESPN profile URLs
// Pattern: https://a.espncdn.com/i/headshots/college-football/players/full/{id}.png
// All others fall back to the styled position-gradient avatar
const ESPN_IDS = {
  "Fernando Mendoza": 4837248, // confirmed: espn.com/college-football/player/_/id/4837248
};

// position gradient colors for avatar fallback
const POS_GRAD = {
  QB:  ["#1e3a6e","#c2410c"],
  RB:  ["#0c2f3f","#f59e0b"],
  WR:  ["#3d0a27","#ec4899"],
  TE:  ["#2a1250","#8b5cf6"],
  OT:  ["#1a2535","#64748b"],
  EDGE:["#3a1800","#f97316"],
  DT:  ["#3a0a0a","#ef4444"],
  LB:  ["#0a2a15","#22c55e"],
  CB:  ["#280a40","#a855f7"],
  S:   ["#082020","#14b8a6"],
};

// PLAYER CARD MODAL
function PlayerModal({ player, onClose }) {
  useEffect(() => {
    const handler = e => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [onClose]);

  const { name, pos, school, rank, age, finalScore, athletic, posRank, rankDelta,
          strengths, concerns, summaryA, summaryB, ath, tech, int: intel, overall } = player;

  const overallColor = overall >= 90 ? '#22c55e' : overall >= 75 ? '#eab308' : '#f97316';
  const scoutLetter = getScoutLetter(overall);
  const projectionLabel = getProjectionLabel(rank);

  return (
    <div className="modal-overlay" onClick={e => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={`${name} scouting report`}>
        <div className="modal-header">
          <div style={{flexShrink:0}}>
            <PlayerAvatar name={name} pos={pos} rank={rank} size={72} />
          </div>
          <div className="modal-header-info">
            <div className="modal-name">{name}</div>
            <div className="modal-meta-row">
              <PosBadge pos={pos} />
              <span className="modal-age">{school} · {age} yo</span>
              {rankDelta !== 0 && <MovementBadge delta={rankDelta} />}
            </div>
            <div style={{marginTop:4}}>
              <span style={{fontFamily:'Barlow Condensed',fontWeight:700,fontSize:12,color:'#d97706',letterSpacing:'0.5px'}}>
                #{rank} Overall · #{posRank} {pos}
              </span>
            </div>
          </div>
          <div style={{textAlign:'right'}}>
            <div className="modal-rank-big">#{rank}</div>
            <div className="modal-rank-label">2026 DRAFT</div>
          </div>
          <button className="modal-close" onClick={onClose} aria-label="Close report">✕</button>
        </div>

        <div className="modal-body">
          {/* Scores */}
          <div className="modal-section full">
            <div className="modal-section-title">Scores & Grade</div>
            <div className="modal-score-grid">
              <div className="modal-score-card">
                <div className="modal-score-card-label">Athletic Score</div>
                <div className="modal-score-card-val" style={{color:'#60a5fa'}}>{athletic.toFixed(1)}</div>
              </div>
              <div className="modal-score-card">
                <div className="modal-score-card-label">Scout Grade</div>
                <div className="modal-score-card-val" style={{color:overallColor}}>{scoutLetter}</div>
              </div>
              <div className="modal-score-card">
                <div className="modal-score-card-label">Total Score</div>
                <div className="modal-score-card-val" style={{color:overallColor}}>{finalScore.toFixed(1)}</div>
              </div>
              <div className="modal-score-card">
                <div className="modal-score-card-label">Pos Rank</div>
                <div className="modal-score-card-val" style={{color:'#fdba74'}}>#{posRank} {pos}</div>
              </div>
            </div>
          </div>

          {/* Trait bars */}
          <div className="modal-section">
            <div className="modal-section-title">Trait Grades</div>
            <TraitBar label="Athleticism" value={ath} cls="ath" />
            <TraitBar label="Technique" value={tech} cls="tech" />
            <TraitBar label="Intelligence" value={intel} cls="int" />
            <TraitBar label="Overall" value={overall} cls="ovr" />
          </div>

          {/* Projection */}
          <div className="modal-section">
            <div className="modal-section-title">Role Projection</div>
            <div className="modal-proj-card">
              <div className="modal-proj-label">NFL PROJECTION</div>
              <div className="modal-proj-val">{projectionLabel}</div>
            </div>
          </div>

          <div className="modal-section full">
            <div className="modal-section-title">Most Recent College Season</div>
            <SeasonStats player={player} />
          </div>

          {/* Strengths */}
          <div className="modal-section">
            <div className="modal-section-title">Strengths</div>
            <div className="pill-list">
              {strengths.map((s, i) => <span key={i} className="pill pill-green">{s}</span>)}
            </div>
          </div>

          {/* Concerns */}
          <div className="modal-section">
            <div className="modal-section-title">Concerns</div>
            <div className="pill-list">
              {concerns.map((c, i) => <span key={i} className="pill pill-red">{c}</span>)}
            </div>
          </div>

          {/* Scout Reports */}
          <div className="modal-section full">
            <div className="modal-section-title">Scout Reports</div>
            <div className="report-summaries">
              <div className="summary-card">
                <div className="summary-scout-tag">Scout Report A</div>
                <div className="summary-text">{summaryA}</div>
              </div>
              <div className="summary-card">
                <div className="summary-scout-tag">Scout Report B</div>
                <div className="summary-text">{summaryB}</div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

// DETAIL PANEL (right side)
function DetailPanel({ player, onClose, onExpand }) {
  if (!player) return null;
  const { name, pos, school, rank, age, finalScore, athletic, posRank, rankDelta,
          strengths, concerns, summaryA, summaryB, ath, tech, int: intel, overall } = player;
  const scoutLetter = getScoutLetter(overall);
  const projectionLabel = getProjectionLabel(rank);

  return (
    <div className="detail-panel">
      <div className="panel-header">
        <div className="panel-actions">
          <button className="panel-expand" onClick={onExpand}>Open Full Report</button>
          <button className="panel-close" onClick={onClose} aria-label="Close player details">✕</button>
        </div>
        <div className="panel-player-name">{name}</div>
        <div className="panel-meta">
          <PosBadge pos={pos} />
          <span className="panel-school">{school} · {age} yo</span>
          {rankDelta !== 0 && <MovementBadge delta={rankDelta} />}
        </div>
        <div style={{marginTop:6}}>
          <span className="panel-rank-badge">#{rank} Overall · #{posRank} {pos}</span>
        </div>
      </div>

      <div className="panel-body">
        {/* Scores */}
        <div>
          <div className="panel-section-title">Scores</div>
          <div className="panel-score-stack">
            <div className="panel-score-chip">
              <span className="panel-score-chip-label">Athletic Score</span>
              <span className="panel-score-chip-value">{athletic.toFixed(1)}</span>
            </div>
            <div className="panel-score-chip">
              <span className="panel-score-chip-label">Scout Grade</span>
              <span className="panel-score-chip-value">{scoutLetter}</span>
            </div>
            <div className="panel-score-chip">
              <span className="panel-score-chip-label">Total Score</span>
              <span className="panel-score-chip-value">{finalScore.toFixed(1)}</span>
            </div>
          </div>
        </div>

        {/* Projection */}
        <div>
          <div className="panel-section-title">Role Projection</div>
          <div className="modal-proj-card" style={{marginTop:4}}>
            <div className="modal-proj-label">NFL PROJECTION</div>
            <div className="modal-proj-val">{projectionLabel}</div>
          </div>
        </div>

        {/* Strengths */}
        <div>
          <div className="panel-section-title">Strengths</div>
          <div className="pill-list">
            {strengths.map((s, i) => <span key={i} className="pill pill-green">{s}</span>)}
          </div>
        </div>

        {/* Concerns */}
        <div>
          <div className="panel-section-title">Concerns</div>
          <div className="pill-list">
            {concerns.map((c, i) => <span key={i} className="pill pill-red">{c}</span>)}
          </div>
        </div>

        {/* Scout Summary A */}
        <div>
          <div className="panel-section-title">Evidence Notes</div>
          <div className="summary-card" style={{marginBottom:8}}>
            <div className="summary-scout-tag">Scout A</div>
            <div className="summary-text">{summaryA}</div>
          </div>
          <div className="summary-card">
            <div className="summary-scout-tag">Scout B</div>
            <div className="summary-text">{summaryB}</div>
          </div>
        </div>

        <div>
          <div className="panel-section-title">Most Recent College Season</div>
          <SeasonStats player={player} />
        </div>
      </div>
    </div>
  );
}

// TWEAKS PANEL
function TweaksPanel({ tweaks, setTweaks, visible }) {
  return (
    <div className={`tweaks-panel ${visible ? 'visible' : ''}`}>
      <div className="tweaks-title">Tweaks</div>
      <div className="tweak-row">
        <span className="tweak-label">Row Density</span>
        <select className="tweak-select" value={tweaks.rowDensity} onChange={e => setTweaks(t => ({...t, rowDensity: e.target.value}))}>
          <option value="compact">Compact</option>
          <option value="comfortable">Comfortable</option>
          <option value="spacious">Spacious</option>
        </select>
      </div>
      <div className="tweak-row">
        <label className="tweak-toggle">
          <input type="checkbox" className="tweak-checkbox" checked={tweaks.highlightTop10} onChange={e => setTweaks(t => ({...t, highlightTop10: e.target.checked}))} />
          <span className="tweak-toggle-label">Highlight top 10</span>
        </label>
      </div>
    </div>
  );
}

// MAIN APP
function App() {
  const [activeFilter, setActiveFilter] = useState('Overall');
  const [search, setSearch] = useState('');
  const [selectedPlayer, setSelectedPlayer] = useState(null);
  const [showModal, setShowModal] = useState(false);
  const [sortCol, setSortCol] = useState('rank');
  const [sortDir, setSortDir] = useState('asc');
  const [tweaks, setTweaks] = useState(TWEAK_DEFAULTS);
  const [showTweaks, setShowTweaks] = useState(false);
  const [isMobile, setIsMobile] = useState(window.innerWidth <= 1100);

  // Listen for tweaks toggle from host
  useEffect(() => {
    const handler = e => {
      if (e.data?.type === '__activate_edit_mode') setShowTweaks(true);
      if (e.data?.type === '__deactivate_edit_mode') setShowTweaks(false);
    };
    window.addEventListener('message', handler);
    window.parent.postMessage({ type: '__edit_mode_available' }, '*');
    return () => window.removeEventListener('message', handler);
  }, []);

  useEffect(() => {
    const saved = localStorage.getItem('nfl_board_tweaks');
    if (saved) try { setTweaks(JSON.parse(saved)); } catch(e){}
  }, []);

  useEffect(() => {
    const onResize = () => setIsMobile(window.innerWidth <= 1100);
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, []);

  const updateTweaks = useCallback(fn => {
    setTweaks(prev => {
      const next = typeof fn === 'function' ? fn(prev) : fn;
      localStorage.setItem('nfl_board_tweaks', JSON.stringify(next));
      window.parent.postMessage({ type: '__edit_mode_set_keys', edits: next }, '*');
      return next;
    });
  }, []);

  const filtered = useMemo(() => {
    let list = PLAYERS;
    if (activeFilter !== 'Overall') {
      list = list.filter(p => POS_TO_FILTER[p.pos] === activeFilter || p.pos === activeFilter);
    }
    if (search.trim()) {
      const q = search.toLowerCase();
      list = list.filter(p => p.name.toLowerCase().includes(q) || p.school.toLowerCase().includes(q) || p.pos.toLowerCase().includes(q));
    }
    // Sort
    list = [...list].sort((a, b) => {
      let va = a[sortCol], vb = b[sortCol];
      if (sortCol === 'name') { va = va.toLowerCase(); vb = vb.toLowerCase(); }
      if (va < vb) return sortDir === 'asc' ? -1 : 1;
      if (va > vb) return sortDir === 'asc' ? 1 : -1;
      return 0;
    });
    return list;
  }, [activeFilter, search, sortCol, sortDir]);

  const handleSort = col => {
    if (sortCol === col) setSortDir(d => d === 'asc' ? 'desc' : 'asc');
    else { setSortCol(col); setSortDir(col === 'rank' ? 'asc' : 'desc'); }
  };

  const handleRowClick = p => {
    setSelectedPlayer(p);
    setShowModal(isMobile);
  };

  const rowPad = tweaks.rowDensity === 'compact' ? '7px 12px' : tweaks.rowDensity === 'spacious' ? '15px 12px' : '11px 12px';
  const avatarSize = tweaks.rowDensity === 'compact' ? 28 : tweaks.rowDensity === 'spacious' ? 44 : 36;

  const SortTh = ({ col, cls, children }) => (
    <th
      className={`${cls || ''} ${sortCol === col ? 'sorted' : ''}`}
      onClick={() => handleSort(col)}
      aria-sort={sortCol === col ? (sortDir === 'asc' ? 'ascending' : 'descending') : 'none'}
    >
      {children}{sortCol === col ? (sortDir === 'asc' ? ' ↑' : ' ↓') : ''}
    </th>
  );

  return (
    <div className="app">
      {/* HEADER */}
      <header className="header">
        <div className="header-logo">
          <img src="./assets/longhorn.png" alt="Texas Longhorns" style={{height:32,width:'auto',objectFit:'contain',display:'block'}} />
          <span className="header-title">BOSSO Top 100 · 2026 NFL Draft Prospects</span>
        </div>
      </header>

      {/* MAIN */}
      <div className={`main ${selectedPlayer && !showModal ? 'panel-open' : ''}`}>
        <div className="board-section">
          {/* CONTROLS */}
          <div className="controls">
            <div className="filter-row">
              {POS_FILTERS.map((f, i) => (
                <React.Fragment key={f}>
                  {i === 1 && <div className="filter-divider" />}
                  <button
                    className={`filter-pill ${activeFilter === f ? 'active' : ''}`}
                    onClick={() => setActiveFilter(f)}
                    aria-pressed={activeFilter === f}
                  >{f}</button>
                </React.Fragment>
              ))}
            </div>
            <div className="search-row">
              <div className="search-wrap">
                <svg className="search-icon" width="14" height="14" fill="none" stroke="#5a7499" strokeWidth="2" viewBox="0 0 24 24"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.35-4.35"/></svg>
                <input
                  className="search-input"
                  aria-label="Search prospects"
                  placeholder="Search player, school, position…"
                  value={search}
                  onChange={e => setSearch(e.target.value)}
                />
              </div>
              <span className="result-count" aria-live="polite">{filtered.length} prospects</span>
            </div>
          </div>

          {/* TABLE */}
          <div className="table-wrap">
            <table className="board-table">
              <thead>
                <tr>
                  <SortTh col="rank" cls="col-rank">Rank</SortTh>
                  <SortTh col="name" cls="col-player">Player</SortTh>
                  <SortTh col="pos" cls="col-pos">Pos</SortTh>
                  <SortTh col="school" cls="col-school">School</SortTh>
                  <SortTh col="age" cls="col-age">Age</SortTh>
                  <SortTh col="athletic" cls="col-athletic">Athletic</SortTh>
                  <SortTh col="overall" cls="col-scout">Scout Grade</SortTh>
                  <th className="col-proj">Projection</th>
                </tr>
              </thead>
              <tbody>
                {filtered.length === 0 ? (
                  <tr><td colSpan="8">
                    <div className="empty-state">
                      <div className="empty-icon">⬜</div>
                      <div className="empty-text">No prospects match your search</div>
                    </div>
                  </td></tr>
                ) : filtered.map(p => {
                  const isTop10 = tweaks.highlightTop10 && p.rank <= 10;
                  const isSelected = selectedPlayer?.rank === p.rank;
                  return (
                    <tr
                      key={p.rank}
                      className={`player-row ${isSelected ? 'selected' : ''}`}
                      onClick={() => handleRowClick(p)}
                      onKeyDown={event => {
                        if (event.key === 'Enter' || event.key === ' ') {
                          event.preventDefault();
                          handleRowClick(p);
                        }
                      }}
                      tabIndex={0}
                      aria-label={`Open report for ${p.name}`}
                    >
                        <td className="col-rank" style={{padding: rowPad}}>
                          <RankCell rank={p.rank} />
                        </td>
                        <td style={{padding: rowPad}}>
                          <div className="player-cell">
                            <PlayerAvatar name={p.name} pos={p.pos} rank={p.rank} size={avatarSize} />
                            <div>
                              <div className={`player-name ${isTop10 ? 'top10' : ''}`}>{p.name}</div>
                            </div>
                          </div>
                        </td>
                        <td style={{padding: rowPad}}><PosBadge pos={p.pos} /></td>
                        <td style={{padding: rowPad, fontSize:12, color:'#5a7499'}}>{p.school}</td>
                        <td className="col-age" style={{padding: rowPad, fontSize:12}}>{p.age}</td>
                        <td className="col-athletic" style={{padding: rowPad}}>
                          <span className={`score-val ${getScoreClass(p.athletic)}`}>{p.athletic.toFixed(1)}</span>
                        </td>
                        <td className="col-scout" style={{padding: rowPad}}>
                          <span className="score-val mid">{getScoutLetter(p.overall)}</span>
                        </td>
                        <td style={{padding: rowPad}}>
                          <span className="proj-text">{getProjectionLabel(p.rank)}</span>
                        </td>
                      </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        {/* DETAIL PANEL — shows on row click when modal is closed */}
        {selectedPlayer && !showModal && (
          <DetailPanel
            player={selectedPlayer}
            onClose={() => setSelectedPlayer(null)}
            onExpand={() => setShowModal(true)}
          />
        )}
      </div>

      {/* MODAL */}
      {showModal && selectedPlayer && (
        <PlayerModal player={selectedPlayer} onClose={() => setShowModal(false)} />
      )}

      {/* TWEAKS */}
      <TweaksPanel tweaks={tweaks} setTweaks={updateTweaks} visible={showTweaks} />
    </div>
  );
}

ReactDOM.createRoot(document.getElementById('root')).render(<App />);
