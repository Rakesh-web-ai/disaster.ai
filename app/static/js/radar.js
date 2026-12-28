/* Live Global & Local Hazard Radar: USGS Seismic, NASA EONET & Local Weather Risk */

(function () {
    let map = null;
    let radarLayer = null;

    function initMap() {
        map = window.EOC.createMap('radar-map', [20, 20], 2);
        radarLayer = L.layerGroup().addTo(map);
    }

    async function loadRadar(lat = null, lon = null) {
        const usgsList = document.getElementById('usgs-list');
        const eonetList = document.getElementById('eonet-list');
        const esc = window.EOC.escapeHtml;

        let url = '/api/radar/';
        if (lat !== null && lon !== null) {
            url += `?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}`;
        }

        try {
            const data = await window.EOC.fetchJson(url);
            const quakes = data.earthquakes || {};
            const eonet = data.natural_events || {};
            radarLayer.clearLayers();

            const qEvents = quakes.events || [];
            document.getElementById('usgs-count').textContent = quakes.available ? `${qEvents.length} events` : 'Offline';

            if (!quakes.available) {
                usgsList.innerHTML = `<div class="small muted">USGS feed unavailable (${esc(quakes.reason || 'Offline')}).</div>`;
            } else if (!qEvents.length) {
                usgsList.innerHTML = '<div class="small muted">No M2.5+ seismic events reported in past 24h.</div>';
            } else {
                usgsList.innerHTML = qEvents.map((ev) => {
                    const prefill = `Earthquake M${ev.mag} reported near ${ev.place} (depth ${ev.depth_km} km). Assess structural safety and emergency readiness.`;
                    const link = `/?prefill=${encodeURIComponent(prefill)}&lat=${ev.lat}&lon=${ev.lon}&location=${encodeURIComponent(ev.place)}`;
                    L.circleMarker([ev.lat, ev.lon], {
                        color: ev.mag >= 5 ? '#ff3b5c' : '#ff6b35',
                        fillColor: ev.mag >= 5 ? '#ff3b5c' : '#ff6b35',
                        fillOpacity: 0.65,
                        radius: Math.max(5, ev.mag * 2.4)
                    })
                    .addTo(radarLayer)
                    .bindPopup(`<b>M${ev.mag} Earthquake</b><br>${esc(ev.place)}<br><a href="${link}">Generate AI Response Plan →</a>`);

                    return `
                    <div class="facility-row">
                        <div>
                            <div style="font-weight:600;font-size:0.88rem;">
                                <span class="badge ${ev.mag >= 5 ? 'badge-critical' : 'badge-high'}">M${esc(ev.mag)}</span>
                                ${esc(ev.place)}
                            </div>
                            <div class="small muted mono">Depth ${esc(ev.depth_km)} km ${ev.distance_km ? '• ' + ev.distance_km + ' km away' : ''}</div>
                        </div>
                        <a href="${link}" class="btn btn-sm">AI Triage →</a>
                    </div>`;
                }).join('');
            }

            const nEvents = eonet.events || [];
            document.getElementById('eonet-count').textContent = eonet.available ? `${nEvents.length} active` : 'Offline';

            if (!eonet.available) {
                eonetList.innerHTML = `<div class="small muted">NASA EONET feed unavailable (${esc(eonet.reason || 'Offline')}).</div>`;
            } else if (!nEvents.length) {
                eonetList.innerHTML = '<div class="small muted">No active EONET hazard events returned.</div>';
            } else {
                eonetList.innerHTML = nEvents.map((ev) => {
                    const hasCoords = ev.lat !== null && ev.lon !== null;
                    const prefill = `Active ${ev.category} event: ${ev.title}. Provide localized emergency preparedness and resource planning.`;
                    const link = hasCoords
                        ? `/?prefill=${encodeURIComponent(prefill)}&lat=${ev.lat}&lon=${ev.lon}&location=${encodeURIComponent(ev.title)}`
                        : `/?prefill=${encodeURIComponent(prefill)}`;

                    if (hasCoords) {
                        L.circleMarker([ev.lat, ev.lon], {
                            color: '#06b6d4',
                            fillColor: '#06b6d4',
                            fillOpacity: 0.7,
                            radius: 7
                        })
                        .addTo(radarLayer)
                        .bindPopup(`<b>${esc(ev.category)}</b><br>${esc(ev.title)}<br><a href="${link}">Generate AI Response Plan →</a>`);
                    }

                    return `
                    <div class="facility-row">
                        <div>
                            <div style="font-weight:600;font-size:0.88rem;">${esc(ev.title)}</div>
                            <div class="small muted">${esc(ev.category)} ${ev.date ? '• ' + esc(ev.date.slice(0, 10)) : ''}</div>
                        </div>
                        <a href="${link}" class="btn btn-sm">AI Triage →</a>
                    </div>`;
                }).join('');
            }
        } catch (err) {
            window.EOC.showToast(`Radar load failed: ${err.message}`, 'error');
        }
    }

    async function scanCoordinates(lat, lon) {
        const box = document.getElementById('local-scan-result');
        const esc = window.EOC.escapeHtml;
        box.innerHTML = 'Scanning weather, seismic proximity & nearest emergency facilities...';
        try {
            const data = await window.EOC.fetchJson(`/api/telemetry/?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}`);
            const loc = data.location || {};
            const w = data.weather || {};
            const facs = data.facilities || [];
            const quakes = data.nearby_earthquakes || [];

            map.setView([lat, lon], 7);
            box.innerHTML = `
            <div class="three-col">
                <div style="padding:0.75rem;border-radius:10px;background:rgba(6,10,20,0.7);border:1px solid var(--border);">
                    <div class="small muted">SCANNED REGION</div>
                    <div style="font-weight:700;margin:0.2rem 0;">${esc(loc.short_name || `${lat.toFixed(3)}, ${lon.toFixed(3)}`)}</div>
                    <div class="small mono muted">${lat.toFixed(4)}, ${lon.toFixed(4)}</div>
                </div>
                <div style="padding:0.75rem;border-radius:10px;background:rgba(6,10,20,0.7);border:1px solid var(--border);">
                    <div class="small muted">WEATHER RISK</div>
                    <div style="font-weight:700;margin:0.2rem 0;">${w.available ? esc(w.risk_level) + ' (' + esc(w.condition) + ')' : 'Offline'}</div>
                    <div class="small mono muted">${w.available ? `${w.temperature_c}°C • Wind ${w.wind_kmh} km/h • Rain ${w.precipitation_mm} mm/h` : ''}</div>
                </div>
                <div style="padding:0.75rem;border-radius:10px;background:rgba(6,10,20,0.7);border:1px solid var(--border);">
                    <div class="small muted">PROXIMITY STATUS</div>
                    <div style="font-weight:700;margin:0.2rem 0;">${quakes.length} nearby quake(s) • ${facs.length} mapped facilities</div>
                    <div class="small muted">${facs[0] ? 'Nearest: ' + esc(facs[0].name) + ' (' + facs[0].distance_km + ' km)' : 'No facilities in 8km'}</div>
                </div>
            </div>`;
            loadRadar(lat, lon);
        } catch (err) {
            box.textContent = `Scan failed: ${err.message}`;
        }
    }

    async function scanByCity() {
        const q = document.getElementById('radar-city-input').value.trim();
        if (q.length < 2) return;
        try {
            const data = await window.EOC.fetchJson(`/api/geocode/?q=${encodeURIComponent(q)}`);
            if (!data.results || !data.results.length) {
                window.EOC.showToast('City not found', 'error');
                return;
            }
            const top = data.results[0];
            scanCoordinates(top.lat, top.lon);
        } catch (err) {
            window.EOC.showToast(`Geocode error: ${err.message}`, 'error');
        }
    }

    document.addEventListener('DOMContentLoaded', () => {
        initMap();
        loadRadar();

        document.getElementById('radar-refresh-btn').addEventListener('click', () => loadRadar());
        document.getElementById('radar-city-btn').addEventListener('click', scanByCity);
        document.getElementById('radar-city-input').addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                e.preventDefault();
                scanByCity();
            }
        });
        document.getElementById('radar-locate-btn').addEventListener('click', () => {
            if (!navigator.geolocation) return;
            navigator.geolocation.getCurrentPosition(
                (pos) => scanCoordinates(pos.coords.latitude, pos.coords.longitude),
                () => window.EOC.showToast('Location denied — type a city name to scan instead', 'info')
            );
        });
    });
})();
