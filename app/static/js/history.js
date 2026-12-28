/* Incident Archive: Live search, filter, synchronized map, status updates & exports */

(function () {
    let map = null;
    let markerLayer = null;
    let allReports = [];

    function initMap() {
        map = window.EOC.createMap('history-map', [20.5937, 78.9629], 5);
        markerLayer = L.layerGroup().addTo(map);
    }

    function applyFiltersAndRender() {
        const q = document.getElementById('hist-search').value.trim().toLowerCase();
        const sev = document.getElementById('hist-severity').value;
        const status = document.getElementById('hist-status').value;
        const dtype = document.getElementById('hist-type').value;
        const sort = document.getElementById('hist-sort').value;

        let filtered = allReports.filter((r) => {
            if (sev !== 'all' && (r.severity || '').toLowerCase() !== sev.toLowerCase()) return false;
            if (status !== 'all' && (r.status || '').toLowerCase() !== status.toLowerCase()) return false;
            if (dtype !== 'all' && (r.disaster_type || '').toLowerCase() !== dtype.toLowerCase()) return false;
            if (q) {
                const hay = `${r.disaster_type} ${r.description} ${r.location_name} ${r.ai_summary} ${r.responder_notes}`.toLowerCase();
                if (!hay.includes(q)) return false;
            }
            return true;
        });

        if (sort === 'risk') {
            filtered.sort((a, b) => (b.risk_score || 0) - (a.risk_score || 0));
        } else if (sort === 'oldest') {
            filtered.sort((a, b) => a.id - b.id);
        } else {
            filtered.sort((a, b) => b.id - a.id);
        }

        // Update export URLs with current query params
        const params = new URLSearchParams();
        if (q) params.set('q', q);
        if (sev !== 'all') params.set('severity', sev);
        if (status !== 'all') params.set('status', status);
        if (dtype !== 'all') params.set('disaster_type', dtype);
        const qs = params.toString();
        document.getElementById('export-csv-btn').href = '/api/export/csv/' + (qs ? '?' + qs : '');
        document.getElementById('export-geojson-btn').href = '/api/export/geojson/' + (qs ? '?' + qs : '');

        renderList(filtered);
        renderMap(filtered);
    }

    function renderMap(reports) {
        markerLayer.clearLayers();
        const bounds = [];
        let pinCount = 0;

        reports.forEach((r) => {
            if (r.latitude === null || r.longitude === null) return;
            pinCount += 1;
            const color = window.EOC.severityColor(r.severity);
            bounds.push([r.latitude, r.longitude]);
            L.circleMarker([r.latitude, r.longitude], {
                color,
                fillColor: color,
                fillOpacity: 0.78,
                radius: 8
            })
            .addTo(markerLayer)
            .bindPopup(`
                <b>#${r.id} ${window.EOC.escapeHtml(r.disaster_type)}</b><br>
                Severity: ${window.EOC.escapeHtml(r.severity)} (${r.risk_score}/100)<br>
                <a href="/incidents/${r.id}/">Open Command Brief →</a>
            `);
        });

        document.getElementById('map-pin-count').textContent = `${pinCount} pins`;
        if (bounds.length > 0) {
            map.fitBounds(bounds, { padding: [30, 30], maxZoom: 12 });
        }
    }

    function renderList(reports) {
        const listEl = document.getElementById('history-list');
        const esc = window.EOC.escapeHtml;
        document.getElementById('hist-count').textContent = `${reports.length} shown`;

        if (!reports.length) {
            listEl.innerHTML = '<div class="small muted">No incident reports match the current filters.</div>';
            return;
        }

        listEl.innerHTML = reports.map((r) => {
            const thumbUrl = r.image_url || window.EOC.disasterImageUrl(r.disaster_type);
            return `
            <div style="padding:0.9rem;border-radius:12px;background:rgba(6,10,20,0.7);border:1px solid var(--border);margin-bottom:0.75rem;">
                <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.75rem;">
                    <div style="display:flex;gap:0.75rem;align-items:flex-start;flex:1;">
                        <img src="${esc(thumbUrl)}" alt="${esc(r.disaster_type)}" style="width:68px;height:68px;object-fit:cover;border-radius:9px;border:1px solid var(--border);flex-shrink:0;">
                        <div>
                            <div style="display:flex;align-items:center;gap:0.5rem;flex-wrap:wrap;">
                                <span class="mono small muted">#${esc(r.id)}</span>
                                <b style="font-size:1rem;">${esc(r.disaster_type)}</b>
                                <span class="badge ${window.EOC.severityBadgeClass(r.severity)}">${esc(r.severity)}</span>
                                <span class="badge badge-unknown mono">Risk ${esc(r.risk_score)}</span>
                            </div>
                            <div class="small muted" style="margin-top:0.25rem;">
                                ${esc(r.location_name || (r.latitude !== null ? r.latitude.toFixed(4) + ', ' + r.longitude.toFixed(4) : 'No GPS'))}
                                &bull; <span class="mono">${window.EOC.timeAgo(r.created_at)}</span>
                                &bull; ${esc(r.ai_provider)}
                            </div>
                        </div>
                    </div>
                </div>

                <p style="margin:0.55rem 0;font-size:0.88rem;color:#cbd5e1;">${esc(r.description)}</p>

                <div style="display:flex;align-items:center;justify-content:space-between;gap:0.5rem;flex-wrap:wrap;margin-top:0.6rem;">
                    <div style="display:flex;align-items:center;gap:0.5rem;">
                        <select class="select hist-status-sel" data-id="${esc(r.id)}" style="padding:0.32rem 0.55rem;font-size:0.78rem;width:auto;">
                            <option value="reported" ${r.status === 'reported' ? 'selected' : ''}>Reported</option>
                            <option value="verified" ${r.status === 'verified' ? 'selected' : ''}>Verified</option>
                            <option value="dispatched" ${r.status === 'dispatched' ? 'selected' : ''}>Dispatched</option>
                            <option value="resolved" ${r.status === 'resolved' ? 'selected' : ''}>Resolved</option>
                        </select>
                        <a href="/incidents/${esc(r.id)}/" class="btn btn-primary btn-sm">Command Brief</a>
                    </div>
                    <button type="button" class="btn btn-danger btn-sm hist-del-btn" data-id="${esc(r.id)}">Delete</button>
                </div>
            </div>`;
        }).join('');

        listEl.querySelectorAll('.hist-status-sel').forEach((sel) => {
            sel.addEventListener('change', async () => {
                const id = sel.getAttribute('data-id');
                try {
                    const res = await window.EOC.fetchJson(`/api/incidents/${id}/status/`, {
                        method: 'PATCH',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ status: sel.value })
                    });
                    const target = allReports.find((x) => x.id === Number(id));
                    if (target) target.status = res.report.status;
                    window.EOC.showToast(`Incident #${id} marked ${sel.value}`, 'success');
                } catch (err) {
                    window.EOC.showToast(`Failed to update: ${err.message}`, 'error');
                }
            });
        });

        listEl.querySelectorAll('.hist-del-btn').forEach((btn) => {
            btn.addEventListener('click', async () => {
                const id = Number(btn.getAttribute('data-id'));
                if (!confirm(`Delete Incident #${id} permanently?`)) return;
                try {
                    await window.EOC.fetchJson(`/api/incidents/${id}/delete/`, { method: 'DELETE' });
                    allReports = allReports.filter((r) => r.id !== id);
                    applyFiltersAndRender();
                    window.EOC.showToast(`Incident #${id} deleted`, 'info');
                } catch (err) {
                    window.EOC.showToast(`Delete failed: ${err.message}`, 'error');
                }
            });
        });
    }

    document.addEventListener('DOMContentLoaded', () => {
        allReports = JSON.parse(document.getElementById('initial-history-reports').textContent);
        initMap();
        applyFiltersAndRender();

        ['hist-search', 'hist-severity', 'hist-status', 'hist-type', 'hist-sort'].forEach((id) => {
            const el = document.getElementById(id);
            el.addEventListener(id === 'hist-search' ? 'input' : 'change', applyFiltersAndRender);
        });

        const retriageBtn = document.getElementById('history-retriage-btn');
        if (retriageBtn) {
            retriageBtn.addEventListener('click', async () => {
                retriageBtn.disabled = true;
                retriageBtn.textContent = 'Upgrading...';
                try {
                    const res = await window.EOC.fetchJson('/api/incidents/retriage-unknown/', { method: 'POST' });
                    const refreshed = await window.EOC.fetchJson('/api/incidents/?limit=500');
                    allReports = refreshed.reports || [];
                    applyFiltersAndRender();
                    document.getElementById('history-legacy-banner').style.display = 'none';
                    window.EOC.showToast(`Upgraded ${res.upgraded_count} legacy reports`, 'success');
                } catch (err) {
                    window.EOC.showToast(`Upgrade failed: ${err.message}`, 'error');
                    retriageBtn.disabled = false;
                }
            });
        }
    });
})();
