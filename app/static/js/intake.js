/* Command Intake Workbench: interactive pin map, live telemetry, async AI triage & survival copilot */

(function () {
    const defaultLat = 20.5937;
    const defaultLon = 78.9629;

    let map = null;
    let pinMarker = null;
    let facilityLayer = null;
    let currentLat = null;
    let currentLon = null;
    let recognition = null;
    let isListening = false;

    const latInput = document.getElementById('lat');
    const lonInput = document.getElementById('lon');
    const locNameInput = document.getElementById('location_name_input');
    const coordReadout = document.getElementById('coord-readout');
    const telemetryPanel = document.getElementById('telemetry-panel');
    const triageOutput = document.getElementById('triage-output');

    function initMap(lat, lon, zoom = 5) {
        map = window.EOC.createMap('map', [lat, lon], zoom);
        facilityLayer = L.layerGroup().addTo(map);

        map.on('click', (e) => {
            setPin(e.latlng.lat, e.latlng.lng, true);
        });
    }

    function setPin(lat, lon, fetchTelemetry = true, zoomLevel = null) {
        currentLat = Number(lat);
        currentLon = Number(lon);
        latInput.value = currentLat.toFixed(6);
        lonInput.value = currentLon.toFixed(6);
        coordReadout.textContent = `${currentLat.toFixed(5)}, ${currentLon.toFixed(5)}`;

        if (!pinMarker) {
            pinMarker = L.marker([currentLat, currentLon], { draggable: true }).addTo(map);
            pinMarker.on('dragend', () => {
                const p = pinMarker.getLatLng();
                setPin(p.lat, p.lng, true);
            });
        } else {
            pinMarker.setLatLng([currentLat, currentLon]);
        }

        if (zoomLevel) {
            map.setView([currentLat, currentLon], zoomLevel);
        } else {
            map.panTo([currentLat, currentLon]);
        }

        if (fetchTelemetry) {
            loadTelemetry(currentLat, currentLon);
        }
    }

    async function loadTelemetry(lat, lon) {
        telemetryPanel.innerHTML = '<div class="small muted">Fetching live Open-Meteo weather, place name &amp; nearby rescue facilities...</div>';
        try {
            const data = await window.EOC.fetchJson(`/api/telemetry/?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}`);
            renderTelemetry(data);
        } catch (err) {
            telemetryPanel.innerHTML = `<div class="small muted">Telemetry offline (${window.EOC.escapeHtml(err.message)}). Coordinates locked locally.</div>`;
        }
    }

    function renderTelemetry(data) {
        const loc = data.location || {};
        const weather = data.weather || {};
        const facilities = data.facilities || [];
        const quakes = data.nearby_earthquakes || [];
        const esc = window.EOC.escapeHtml;

        if (loc.short_name) {
            locNameInput.value = loc.short_name;
        }

        facilityLayer.clearLayers();
        facilities.slice(0, 8).forEach((f) => {
            const color = f.category === 'Hospital' || f.category === 'Clinic' ? '#10b981' :
                          f.category === 'Fire Station' ? '#ff6b35' : '#06b6d4';
            L.circleMarker([f.lat, f.lon], {
                color,
                fillColor: color,
                fillOpacity: 0.78,
                radius: 6
            })
            .addTo(facilityLayer)
            .bindPopup(`<b>${esc(f.name)}</b><br>${esc(f.category)} &bull; ${f.distance_km} km ${esc(f.bearing)}`);
        });

        let html = '';
        if (loc.short_name) {
            html += `<div style="margin-bottom:0.65rem;font-size:0.88rem;"><b>Resolved Place:</b> ${esc(loc.short_name)}</div>`;
        }

        if (weather.available) {
            const riskClass = weather.risk_level === 'Normal' ? 'badge-low' : 'badge-high';
            html += `
            <div style="padding:0.7rem;border-radius:9px;background:rgba(6,10,20,0.72);border:1px solid var(--border);margin-bottom:0.7rem;">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;flex-wrap:wrap;">
                    <span class="small"><b>Live Weather:</b> ${esc(weather.condition)} &bull; <span class="mono">${weather.temperature_c}&deg;C</span></span>
                    <span class="badge ${riskClass}">${esc(weather.risk_level)}</span>
                </div>
                <div class="small muted mono" style="margin-top:0.35rem;">
                    Wind ${weather.wind_kmh} km/h (gusts ${weather.wind_gusts_kmh} km/h) &bull; Rain ${weather.precipitation_mm} mm/h &bull; Humidity ${weather.humidity_pct}%
                </div>
            </div>`;
        }

        if (quakes.length > 0) {
            const q0 = quakes[0];
            html += `
            <div style="padding:0.6rem 0.75rem;border-radius:9px;background:rgba(255,59,92,0.14);border:1px solid rgba(255,59,92,0.4);margin-bottom:0.7rem;font-size:0.82rem;">
                <b>USGS Seismic Proximity Alert:</b> M${q0.mag} earthquake ${q0.distance_km} km away (${esc(q0.place)})
            </div>`;
        }

        html += '<div class="small muted" style="margin-bottom:0.35rem;">NEAREST EMERGENCY FACILITIES (OSM LIVE)</div>';
        if (facilities.length === 0) {
            html += '<div class="small muted">No mapped emergency facilities within 8 km (or Overpass offline).</div>';
        } else {
            html += facilities.slice(0, 4).map((f) => `
                <div class="facility-row">
                    <div>
                        <div style="font-size:0.85rem;font-weight:600;">${esc(f.name)}</div>
                        <div class="small muted">${esc(f.category)} &bull; <span class="mono">${f.distance_km} km ${esc(f.bearing)}</span></div>
                    </div>
                    <a href="${esc(f.directions_url)}" target="_blank" rel="noopener" class="btn btn-sm">Route</a>
                </div>
            `).join('');
        }

        telemetryPanel.innerHTML = html;
    }

    function useDeviceGps() {
        if (!navigator.geolocation) {
            window.EOC.showToast('Browser geolocation is unavailable — click map to set pin', 'error');
            return;
        }
        navigator.geolocation.getCurrentPosition(
            (pos) => {
                setPin(pos.coords.latitude, pos.coords.longitude, true, 14);
                window.EOC.showToast('GPS coordinates locked', 'success');
            },
            () => {
                window.EOC.showToast('Location access denied — search a city or click map to pin', 'info');
                if (currentLat === null) {
                    setPin(defaultLat, defaultLon, false, 5);
                }
            },
            { enableHighAccuracy: true, timeout: 6000 }
        );
    }

    async function searchLocation() {
        const q = document.getElementById('geo-search').value.trim();
        const box = document.getElementById('geo-results');
        if (q.length < 2) return;
        box.innerHTML = '<div class="geo-hit muted">Searching...</div>';
        box.classList.add('open');
        try {
            const data = await window.EOC.fetchJson(`/api/geocode/?q=${encodeURIComponent(q)}`);
            const hits = data.results || [];
            if (!hits.length) {
                box.innerHTML = '<div class="geo-hit muted">No locations found. Click map to pin manually.</div>';
                return;
            }
            box.innerHTML = hits.map((h, i) => `
                <div class="geo-hit" data-idx="${i}">${window.EOC.escapeHtml(h.name)}</div>
            `).join('');
            box.querySelectorAll('.geo-hit').forEach((el) => {
                el.addEventListener('click', () => {
                    const hit = hits[Number(el.getAttribute('data-idx'))];
                    locNameInput.value = hit.name;
                    setPin(hit.lat, hit.lon, true, 13);
                    box.classList.remove('open');
                });
            });
        } catch {
            box.innerHTML = '<div class="geo-hit muted">Geocoding unavailable offline. Click map directly.</div>';
        }
    }

    function setPipelineStep(activeIdx) {
        const pipeline = document.getElementById('pipeline');
        pipeline.classList.add('active');
        pipeline.querySelectorAll('.p-step').forEach((el) => {
            const step = Number(el.getAttribute('data-step'));
            el.classList.remove('running', 'done');
            if (step < activeIdx) el.classList.add('done');
            else if (step === activeIdx) el.classList.add('running');
        });
    }

    function renderCommandBrief(report, fallbackNotes = []) {
        const esc = window.EOC.escapeHtml;
        const sevClass = window.EOC.severityBadgeClass(report.severity);
        const sevColor = window.EOC.severityColor(report.severity);
        const thumbUrl = report.image_url || window.EOC.disasterImageUrl(report.disaster_type);
        const checkKey = `eoc_checks_${report.id}`;
        let savedChecks = {};
        try {
            savedChecks = JSON.parse(localStorage.getItem(checkKey) || '{}');
        } catch {
            savedChecks = {};
        }

        const actionsHtml = (report.actions || []).map((act, idx) => {
            const checked = !!savedChecks[idx];
            return `
            <label class="checklist-item ${checked ? 'checked' : ''}">
                <input type="checkbox" data-check-idx="${idx}" ${checked ? 'checked' : ''}>
                <span>${esc(act)}</span>
            </label>`;
        }).join('') || '<div class="small muted">No immediate actions generated.</div>';

        const warningsHtml = (report.warnings || []).map((w) => `
            <div class="warning-item">${esc(w)}</div>
        `).join('') || '<div class="small muted">Standard situational caution advised.</div>';

        const resourcesHtml = (report.resources || []).map((res) => {
            if (typeof res === 'string') {
                return `<div class="facility-row"><span>${esc(res)}</span><span class="badge badge-cyan">Needed</span></div>`;
            }
            const pClass = res.priority === 'Critical' ? 'badge-critical' : res.priority === 'High' ? 'badge-high' : 'badge-medium';
            return `
            <div class="facility-row">
                <div>
                    <div style="font-weight:600;font-size:0.88rem;">${esc(res.item)}</div>
                    <div class="small muted mono">Qty: ${esc(res.quantity)}</div>
                </div>
                <span class="badge ${pClass}">${esc(res.priority)}</span>
            </div>`;
        }).join('');

        const firstAidHtml = (report.first_aid || []).map((fa) => `
            <li style="margin-bottom:0.35rem;">${esc(fa)}</li>
        `).join('');

        const contactsHtml = (report.emergency_contacts || []).map((c) => `
            <a href="tel:${esc(c.number)}" class="btn btn-sm">${esc(c.number)} — ${esc(c.label)}</a>
        `).join('');

        const facilitiesHtml = (report.nearby_facilities || []).slice(0, 6).map((f) => `
            <div class="facility-row">
                <div>
                    <div style="font-weight:600;font-size:0.86rem;">${esc(f.name)}</div>
                    <div class="small muted">${esc(f.category)} &bull; <span class="mono">${esc(f.distance_km)} km ${esc(f.bearing)}</span></div>
                </div>
                <a href="${esc(f.directions_url)}" target="_blank" rel="noopener" class="btn btn-sm">Directions</a>
            </div>
        `).join('') || '<div class="small muted">No nearby facilities cached for this coordinate.</div>';

        const sosText = `EMERGENCY [${report.disaster_type} - ${report.severity}]: ${report.evacuation_posture}. Loc: ${report.location_name || (report.latitude + ',' + report.longitude)}. Desc: ${report.description}`;

        triageOutput.style.display = 'block';
        triageOutput.innerHTML = `
        <div class="panel">
            <div class="panel-header">
                <div style="display:flex;align-items:center;gap:0.9rem;">
                    <img src="${esc(thumbUrl)}" alt="${esc(report.disaster_type)}" style="width:68px;height:68px;object-fit:cover;border-radius:10px;border:1px solid rgba(6,182,212,0.4);">
                    <div>
                        <div style="display:flex;align-items:center;gap:0.55rem;flex-wrap:wrap;">
                            <h2 style="margin:0;">Incident #${esc(report.id)}: ${esc(report.disaster_type)}</h2>
                            <span class="badge ${sevClass}">${esc(report.severity)}</span>
                            <span class="badge badge-cyan">Confidence ${Math.round((report.confidence || 0) * 100)}%</span>
                            <span class="badge badge-unknown">${esc(report.ai_provider)} &bull; <span class="mono">${esc(report.latency_ms)} ms</span></span>
                        </div>
                        <div class="small muted" style="margin-top:0.3rem;">
                            Location: ${esc(report.location_name || 'Pinned Coordinates')} (${esc(report.latitude ?? 'N/A')}, ${esc(report.longitude ?? 'N/A')}) &bull; Affected: ${esc(report.people_affected)}
                        </div>
                    </div>
                </div>

                <div class="chip-row no-print" style="margin-bottom:0;">
                    <button type="button" class="btn btn-sm" id="speak-brief-btn">Read Aloud</button>
                    <button type="button" class="btn btn-sm" id="copy-brief-btn">Copy SOS Brief</button>
                    <a class="btn btn-sm" target="_blank" rel="noopener" href="https://wa.me/?text=${encodeURIComponent(sosText)}">WhatsApp</a>
                    <button type="button" class="btn btn-sm" onclick="window.print()">Print / PDF</button>
                    <a class="btn btn-primary btn-sm" href="/incidents/${esc(report.id)}/">Full Brief</a>
                </div>
            </div>

            <div class="alert-banner info" style="margin-bottom:1rem;">
                <div>
                    <div class="small muted">RECOMMENDED EVACUATION &amp; RESPONSE POSTURE</div>
                    <div style="font-size:1.05rem;font-weight:700;">${esc(report.evacuation_posture)}</div>
                    <div class="small" style="margin-top:0.25rem;">${esc(report.ai_summary)}</div>
                </div>
                <div style="min-width:170px;">
                    <div class="small muted">COMPOSITE RISK INDEX</div>
                    <div class="mono" style="font-size:1.35rem;font-weight:700;color:${sevColor};">${esc(report.risk_score)} / 100</div>
                    <div class="risk-meter"><div class="risk-meter-fill" style="width:${esc(report.risk_score)}%;background:${sevColor};"></div></div>
                </div>
            </div>

            ${fallbackNotes.length ? `<div class="small muted" style="margin-bottom:0.8rem;">Engine note: ${esc(fallbackNotes.join(' | '))}</div>` : ''}

            <div class="two-col">
                <div>
                    <h3 style="font-size:0.98rem;">Immediate Action Checklist</h3>
                    <div id="action-checklist">${actionsHtml}</div>

                    <h3 style="font-size:0.98rem;margin-top:1rem;">Critical Safety Warnings</h3>
                    ${warningsHtml}
                </div>

                <div>
                    <h3 style="font-size:0.98rem;">Resource Dispatch Manifest</h3>
                    ${resourcesHtml}

                    <h3 style="font-size:0.98rem;margin-top:1rem;">First-Aid &amp; Survival Protocol</h3>
                    <ul style="margin:0.35rem 0 0.9rem 1.15rem;padding:0;font-size:0.88rem;">${firstAidHtml}</ul>

                    <h3 style="font-size:0.98rem;">Emergency Helplines</h3>
                    <div class="chip-row">${contactsHtml}</div>
                </div>
            </div>

            <div class="two-col" style="margin-top:1rem;">
                <div>
                    <h3 style="font-size:0.98rem;">Nearest Hospitals, Fire &amp; Shelters</h3>
                    ${facilitiesHtml}
                </div>

                <div class="no-print">
                    <h3 style="font-size:0.98rem;">Live Survival &amp; Dispatch Copilot</h3>
                    <div class="chat-box" id="copilot-chat-box">
                        <div class="chat-msg assistant">Copilot ready for Incident #${esc(report.id)}. Ask specific questions about evacuation, injuries, hazards, or resource staging.</div>
                    </div>
                    <div class="chip-row">
                        <button type="button" class="chip copilot-q" data-q="Should we evacuate now or shelter in place?">Evacuate vs Shelter?</button>
                        <button type="button" class="chip copilot-q" data-q="Someone has severe bleeding — what first aid until ambulance arrives?">Severe Bleeding Help</button>
                        <button type="button" class="chip copilot-q" data-q="What should we pack in an urgent 2-minute go-bag?">2-Min Go-Bag</button>
                    </div>
                    <form id="copilot-form" style="display:flex;gap:0.5rem;">
                        <input type="text" id="copilot-input" class="input" placeholder="Ask survival or responder follow-up question...">
                        <button type="submit" class="btn btn-primary btn-sm">Ask</button>
                    </form>
                </div>
            </div>
        </div>`;

        triageOutput.querySelectorAll('[data-check-idx]').forEach((cb) => {
            cb.addEventListener('change', () => {
                const idx = cb.getAttribute('data-check-idx');
                savedChecks[idx] = cb.checked;
                localStorage.setItem(checkKey, JSON.stringify(savedChecks));
                cb.closest('.checklist-item').classList.toggle('checked', cb.checked);
            });
        });

        document.getElementById('copy-brief-btn').addEventListener('click', async () => {
            try {
                await navigator.clipboard.writeText(sosText);
                window.EOC.showToast('Formatted SOS brief copied', 'success');
            } catch {
                window.EOC.showToast('Copy failed', 'error');
            }
        });

        document.getElementById('speak-brief-btn').addEventListener('click', () => {
            if (!('speechSynthesis' in window)) {
                window.EOC.showToast('Speech synthesis not supported in this browser', 'error');
                return;
            }
            window.speechSynthesis.cancel();
            const speechText = `${report.disaster_type}, ${report.severity} severity. Posture: ${report.evacuation_posture}. Immediate actions: ${(report.actions || []).join('. ')}`;
            const utter = new SpeechSynthesisUtterance(speechText);
            utter.rate = 1.02;
            window.speechSynthesis.speak(utter);
            window.EOC.showToast('Reading life-safety instructions aloud', 'info');
        });

        const chatBox = document.getElementById('copilot-chat-box');
        const chatInput = document.getElementById('copilot-input');

        async function sendCopilotQuestion(q) {
            if (!q.trim()) return;
            const userEl = document.createElement('div');
            userEl.className = 'chat-msg user';
            userEl.textContent = q;
            chatBox.appendChild(userEl);
            chatBox.scrollTop = chatBox.scrollHeight;
            chatInput.value = '';

            try {
                const res = await window.EOC.fetchJson(`/api/incidents/${report.id}/chat/`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ message: q })
                });
                const botEl = document.createElement('div');
                botEl.className = 'chat-msg assistant';
                botEl.textContent = `${res.assistant_message.content}\n\n— ${res.assistant_message.provider}`;
                chatBox.appendChild(botEl);
                chatBox.scrollTop = chatBox.scrollHeight;
            } catch (err) {
                window.EOC.showToast(`Copilot error: ${err.message}`, 'error');
            }
        }

        document.getElementById('copilot-form').addEventListener('submit', (e) => {
            e.preventDefault();
            sendCopilotQuestion(chatInput.value);
        });
        triageOutput.querySelectorAll('.copilot-q').forEach((btn) => {
            btn.addEventListener('click', () => sendCopilotQuestion(btn.getAttribute('data-q')));
        });

        triageOutput.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }

    function initForm() {
        const form = document.getElementById('intake-form');
        const submitBtn = document.getElementById('submit-btn');
        const textArea = document.getElementById('text');
        const peopleEl = document.getElementById('people_affected');
        const injuriesEl = document.getElementById('injuries_reported');
        const trappedEl = document.getElementById('trapped_reported');
        const presetCards = document.querySelectorAll('#preset-chips .preset-photo-card');

        presetCards.forEach((card) => {
            card.addEventListener('click', () => {
                presetCards.forEach((c) => c.classList.remove('selected'));
                card.classList.add('selected');
                textArea.value = card.getAttribute('data-preset') || '';
                if (card.getAttribute('data-people')) peopleEl.value = card.getAttribute('data-people');
                injuriesEl.checked = card.getAttribute('data-injuries') === 'true';
                trappedEl.checked = card.getAttribute('data-trapped') === 'true';
                textArea.focus();
            });
        });

        const voiceBtn = document.getElementById('voice-btn');
        voiceBtn.addEventListener('click', () => {
            const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
            if (!SpeechRec) {
                window.EOC.showToast('Voice recognition not supported in this browser', 'error');
                return;
            }
            if (isListening && recognition) {
                recognition.stop();
                return;
            }
            recognition = new SpeechRec();
            recognition.lang = document.getElementById('voice-lang').value || 'en-IN';
            recognition.continuous = true;
            recognition.interimResults = false;

            recognition.onstart = () => {
                isListening = true;
                voiceBtn.textContent = 'Stop Listening...';
                voiceBtn.classList.add('btn-sos');
            };
            recognition.onresult = (event) => {
                const last = event.results[event.results.length - 1][0].transcript;
                textArea.value = (textArea.value ? textArea.value + ' ' : '') + last.trim();
            };
            recognition.onerror = () => {
                isListening = false;
                voiceBtn.textContent = 'Voice Dictate';
                voiceBtn.classList.remove('btn-sos');
            };
            recognition.onend = () => {
                isListening = false;
                voiceBtn.textContent = 'Voice Dictate';
                voiceBtn.classList.remove('btn-sos');
            };
            recognition.start();
        });

        const dropzone = document.getElementById('dropzone');
        const imgInput = document.getElementById('image-input');
        const previewWrap = document.getElementById('image-preview-wrap');
        const previewImg = document.getElementById('preview');
        const imgMeta = document.getElementById('image-meta');

        function handleFile(file) {
            if (!file) return;
            previewImg.src = URL.createObjectURL(file);
            imgMeta.textContent = `${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
            previewWrap.style.display = 'flex';
        }

        dropzone.addEventListener('click', () => imgInput.click());
        dropzone.addEventListener('dragover', (e) => {
            e.preventDefault();
            dropzone.classList.add('dragover');
        });
        dropzone.addEventListener('dragleave', () => dropzone.classList.remove('dragover'));
        dropzone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropzone.classList.remove('dragover');
            if (e.dataTransfer.files.length) {
                imgInput.files = e.dataTransfer.files;
                handleFile(e.dataTransfer.files[0]);
            }
        });
        imgInput.addEventListener('change', (e) => {
            if (e.target.files.length) handleFile(e.target.files[0]);
        });
        document.getElementById('clear-image-btn').addEventListener('click', () => {
            imgInput.value = '';
            previewWrap.style.display = 'none';
        });

        document.getElementById('clear-form-btn').addEventListener('click', () => {
            form.reset();
            presetCards.forEach((c) => c.classList.remove('selected'));
            previewWrap.style.display = 'none';
            if (currentLat !== null && currentLon !== null) {
                latInput.value = currentLat.toFixed(6);
                lonInput.value = currentLon.toFixed(6);
            }
            window.EOC.showToast('Intake form cleared', 'info');
        });

        form.addEventListener('submit', async (e) => {
            e.preventDefault();
            if (!textArea.value.trim() && !imgInput.files.length) {
                window.EOC.showToast('Describe the emergency or attach an image first.', 'error');
                return;
            }

            submitBtn.disabled = true;
            submitBtn.textContent = 'Running AI Triage...';
            setPipelineStep(1);
            const t1 = setTimeout(() => setPipelineStep(2), 450);
            const t2 = setTimeout(() => setPipelineStep(3), 1200);

            try {
                const fd = new FormData(form);
                const data = await window.EOC.fetchJson('/api/analyze/', {
                    method: 'POST',
                    body: fd
                });
                clearTimeout(t1);
                clearTimeout(t2);
                setPipelineStep(4);
                setTimeout(() => setPipelineStep(5), 250);
                renderCommandBrief(data.report, data.fallback_notes || []);
                window.EOC.showToast(`Incident #${data.report.id} triaged via ${data.report.ai_provider}`, 'success');
            } catch (err) {
                clearTimeout(t1);
                clearTimeout(t2);
                document.getElementById('pipeline').classList.remove('active');
                window.EOC.showToast(`Triage failed: ${err.message}`, 'error');
            } finally {
                submitBtn.disabled = false;
                submitBtn.textContent = 'Analyze & Generate Command Brief';
            }
        });
    }

    document.addEventListener('DOMContentLoaded', () => {
        const prefillEl = document.getElementById('prefill-data');
        const prefill = prefillEl ? JSON.parse(prefillEl.textContent) : {};
        const initialEl = document.getElementById('initial-report-data');
        const initialReport = initialEl ? JSON.parse(initialEl.textContent) : null;

        const hasPrefillCoords = prefill.lat !== null && prefill.lon !== null && prefill.lat !== undefined;
        initMap(hasPrefillCoords ? prefill.lat : defaultLat, hasPrefillCoords ? prefill.lon : defaultLon, hasPrefillCoords ? 11 : 5);

        if (prefill.text) {
            document.getElementById('text').value = prefill.text;
        }
        if (prefill.location_name) {
            locNameInput.value = prefill.location_name;
        }

        if (hasPrefillCoords) {
            setPin(prefill.lat, prefill.lon, true, 11);
        } else {
            useDeviceGps();
        }

        document.getElementById('locate-me-btn').addEventListener('click', useDeviceGps);
        document.getElementById('geo-search-btn').addEventListener('click', searchLocation);
        document.getElementById('geo-search').addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                e.preventDefault();
                searchLocation();
            }
        });

        initForm();

        if (initialReport) {
            renderCommandBrief(initialReport);
        }
    });
})();
