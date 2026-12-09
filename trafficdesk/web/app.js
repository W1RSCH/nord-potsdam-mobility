(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
  const minutesToTime = (minutes) => `${String(Math.floor(minutes / 60) % 24).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
  const timeToMinutes = (value) => { const [h, m] = String(value || "08:00").split(":").map(Number); return Math.max(0, Math.min(1439, h * 60 + (m || 0))); };
  const sensorColors = {
    "Videodetektion / Kamera": "#65daca", "Induktionsschleife": "#ffbe66",
    "Wetter / Umwelt / Lärm": "#71aeff", "Wetterstation": "#71aeff",
    "Verkehrszählung Kfz": "#f67e9b", "Rad- und Fußverkehrszählung": "#a5d875",
    "Radar / LiDAR": "#cf9aff", "Bluetooth / WLAN-Reisezeit": "#ffe581",
    "ÖPNV-Fahrgastzählung": "#63d0ff", "Parkraumerfassung": "#e6abd1",
    "Intelligente LSA-Steuerung": "#f98b68", "LSA-Status": "#f98b68",
    "Netzwerkmonitor": "#a7a5fe"
  };
  const sensorColor = sensor => Object.hasOwn(sensorColors, sensor.type) ? sensorColors[sensor.type] : "#c2cfce";
  const measureEffectKeys = ["demand_pct", "capacity_pct", "speed_pct", "transit_delay_pct",
                             "bike_speed_pct", "car_to_transit_pct", "transit_capacity_pct"];
  const metrics = [
    ["flow", "Linklast im Netz", "Modellwert", "↗", 0],
    ["utilization", "Kfz-Auslastung", "%", "◫", -1],
    ["speed", "Ø Kfz-Geschwindigkeit", "km/h", "⌁", 1],
    ["travel_time", "Reisezeit im Netz", "Min. je Link", "◷", -1],
    ["car_demand_index", "Kfz-Nachfrage aus Verkehrsmittelwahl", "Index", "↗", 0],
    ["transit_delay", "ÖPNV-Verspätung", "Min.", "↔", -1],
    ["transit_demand_index", "ÖPNV-Nachfrage", "Index", "↗", 0],
    ["transit_capacity_index", "ÖPNV-Platzangebot", "Index", "◫", 0],
    ["transit_occupancy", "ÖPNV-Auslastung", "%", "◫", 0],
    ["bike_flow", "Radverkehr", "Rad/h je Zählstelle", "◉", 0],
    ["bike_speed", "Ø Radgeschwindigkeit", "km/h", "↗", 0],
  ];
  const app = {boot:null, map:null, roadsLayer:null, signalLayer:null, sensorLayer:null, eventLayer:null, measureLayer:null, routeLayers:null, current:null, minute:480, eventId:"", eventsEnabled:localStorage.getItem("trafficdesk.events_enabled")!=="false", mapCase:"managed", mapMetric:"speed", strategyMode:"auto", sessionMode:false, running:false, busy:false, playTimer:null, eventPlacementDraft:null, measurePlacementDraft:null, expandedEvent:null, expandedMeasure:null, selectedEvent:null, selectedStrategy:null, selectedMeasure:null, selectedRunIds:[], expandedRunIds:[], toastTimer:null};

  async function api(url, options = {}) {
    const response = await fetch(url, {headers:{"Content-Type":"application/json"}, ...options});
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || `Anfrage fehlgeschlagen (${response.status})`);
    if (app.sessionMode && String(options.method||"GET").toUpperCase()==="POST") {
      try {
        const project=await api("/api/project/export");
        localStorage.setItem("trafficdesk.hosted_project",JSON.stringify(project));
      } catch (error) { showToast(`Lokale Sicherung fehlgeschlagen: ${error.message}`); }
    }
    return data;
  }

  function showToast(message) {
    const toast = $("#toast"); toast.textContent = message; toast.classList.add("show");
    clearTimeout(app.toastTimer); app.toastTimer = setTimeout(() => toast.classList.remove("show"), 2400);
  }

  function setScreen(name) {
    $$(".nav-item").forEach((button) => button.classList.toggle("active", button.dataset.screen === name));
    $$(".screen").forEach((section) => section.classList.toggle("active", section.id === `screen-${name}`));
    const titles = {live:"Lagebild & Simulation", sensors:"Sensoren", events:"Ereigniskalender", strategies:"Strategien & Maßnahmen"};
    $("#top-title").textContent = titles[name] || titles.live;
    if (name === "live") setTimeout(() => app.map?.invalidateSize(), 100);
  }

  function initMap() {
    if (!window.L) { $("#network-meta").textContent = "Kartenbibliothek konnte nicht geladen werden"; return; }
    app.map = L.map("map", {zoomControl:false, preferCanvas:true, renderer:L.canvas({padding:0.35}), attributionControl:true}).fitBounds(app.boot.bounds, {padding:[18,18]});
    app.map.createPane("sensors").style.zIndex = "625";
    L.control.zoom({position:"bottomright"}).addTo(app.map);
    app.baseLayers = {
      minimal: null,
      classic: L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {maxZoom:19, attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'}),
      satellite: L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {maxZoom:19, attribution:'Tiles &copy; Esri — Source: Esri, Maxar, Earthstar Geographics'})
    };
    app.baseLayers.classic.addTo(app.map);
    $("#map-style").value = "classic";
    app.roadsLayer = new RoadCanvas(app.boot.network.features, roadStyle).addTo(app.map);
    app.eventLayer = L.layerGroup().addTo(app.map);
    app.measureLayer = L.layerGroup().addTo(app.map);
    app.sensorLayer = L.layerGroup().addTo(app.map);
    app.routeLayers = null;
    app.signalLayer = new SignalCanvas(app.boot.lsa_signals || []);
    function placeAt(latlng) {
      if (app.sensorDraft) { const draft = app.sensorDraft; app.sensorDraft = null; app.map.getContainer().style.cursor=""; $("#map-hint").classList.remove("active"); api("/api/sensors/save", {method:"POST",body:JSON.stringify({...draft,location:[latlng.lng,latlng.lat]})}).then(async()=>{await reloadWorkspace(); renderSensors(); showToast("Sensor am zulässigen Standort gespeichert");}).catch(e=>showToast(e.message)); return; }
      if (app.eventPlacementDraft) { const draft=app.eventPlacementDraft;app.eventPlacementDraft=null;app.map.getContainer().style.cursor="";$("#map-hint").classList.remove("active");api("/api/events/placements/save",{method:"POST",body:JSON.stringify({...draft,location:[latlng.lng,latlng.lat]})}).then(async()=>{await reloadWorkspace();app.expandedEvent=draft.event_id;renderBootstrap();await refreshAfterCurrent();showToast("Ereignisplatzierung gespeichert");}).catch(e=>showToast(e.message));return; }
      if (app.measurePlacementDraft) { const draft=app.measurePlacementDraft;app.measurePlacementDraft=null;app.map.getContainer().style.cursor="";$("#map-hint").classList.remove("active");api("/api/measures/placements/save",{method:"POST",body:JSON.stringify({...draft,location:[latlng.lng,latlng.lat]})}).then(async()=>{await reloadWorkspace();app.expandedMeasure=draft.measure_id;renderMeasures();renderMeasuresOnMap();await refreshAfterCurrent();showToast("Maßnahmenplatzierung gespeichert");}).catch(e=>showToast(e.message));return; }
    }
    const mapContainer=app.map.getContainer();
    mapContainer.addEventListener("pointerdown", e=>{if(!(app.sensorDraft||app.eventPlacementDraft||app.measurePlacementDraft))return; if(e.button!==0)return; e.preventDefault(); e.stopPropagation(); const ll=app.map.mouseEventToLatLng(e); placeAt(ll);}, true);
    updateLegend(); renderEventsOnMap();
  }

  function metricFor(id) { return app.metricIndex?.get(id); }
  function colorFor(metric) {
    if (!metric) return "#536469";
    if (app.mapMetric === "speed") {
      const speed = metric.speed;
      return speed < 15 ? "#f06a66" : speed < 25 ? "#f39b5b" : speed < 35 ? "#e4c56f" : speed < 48 ? "#79c7a6" : "#63d5b0";
    }
    if (app.mapMetric === "vc") {
      return metric.vc > 1.2 ? "#ef6260" : metric.vc > 1 ? "#f08b5b" : metric.vc > .85 ? "#d2be6f" : metric.vc > .65 ? "#76c9a7" : "#5fc9b0";
    }
    return metric.queue > 100 ? "#ef6260" : metric.queue > 50 ? "#f08b5b" : metric.queue > 15 ? "#d2be6f" : "#69cdb1";
  }
  function roadStyle(feature) {
    const data = metricFor(feature.id || feature.properties.id);
    const major = ["motorway","trunk","primary","secondary"].includes(feature.properties.highway);
    return {color:colorFor(data), weight:major ? 3.2 : 1.6, opacity:data?.affected ? .95 : (major ? .81 : .62), lineCap:"round", lineJoin:"round"};
  }
  function refreshRoadStyle() {
    app.roadsLayer?.redraw();
  }

  function eventLatLng(event) {
    if (event.location) return [event.location[1], event.location[0]];
    const target = event.edge_id || app.boot.target_link;
    const feature = app.boot.network.features.find((f) => f.id === target) || app.boot.network.features.find((f) => f.properties.id === target);
    if (feature) { const points = feature.geometry.coordinates; const middle = points[Math.floor(points.length / 2)]; return [middle[1], middle[0]]; }
    return app.map?.getCenter() || [52.43,13.07];
  }
  function renderEventsOnMap() {
    if (!app.eventLayer || !app.map) return;
    const activeEvents = (app.current?.active_events || []).map(event => event.id).join("|");
    const previous = app.renderedEvents;
    if (previous?.templates === app.boot.events && previous.active === activeEvents && previous.enabled === app.eventsEnabled) return;
    app.renderedEvents = {templates: app.boot.events, active: activeEvents, enabled: app.eventsEnabled};
    app.eventLayer.clearLayers();
    if (!app.eventsEnabled) return;
    for (const template of app.boot.events) {
      const color=template.scope==="bridge"?"#f472b6":template.category==="Planbar"?"#c084fc":"#fb923c";
      if (template.scope === "area" || template.type === "weather") { if (app.current?.active_events?.some(e=>e.template_id===template.id||e.id===template.id)) L.rectangle(app.boot.bounds,{color,weight:1,fillColor:color,fillOpacity:.06,interactive:false}).addTo(app.eventLayer); continue; }
      for (const placement of template.placements||[]) {
        const latlng=eventLatLng(placement);const active=template.enabled&&placement.enabled&&app.current?.active_events?.some(e=>e.template_id===template.id&&e.placement_id===placement.id);
        if(template.scope==="radius"&&active)L.circle(latlng,{radius:template.radius_m||500,color,weight:1,fillColor:color,fillOpacity:.07,interactive:false}).addTo(app.eventLayer);
        const marker=L.marker(latlng,{icon:L.divIcon({className:"",html:`<div class="event-marker" style="background:${color};opacity:${active?1:.4}"></div>`,iconSize:[18,18],iconAnchor:[9,9]})});
        marker.bindPopup(`<b>${escapeHtml(template.name)}</b><br><small>${escapeHtml(placement.road_name||"Kartenpunkt")} · ${minutesToTime(placement.start)} · ${placement.duration} Min. · ${placement.enabled?"aktiv":"aus"}</small>`);marker.addTo(app.eventLayer);
      }
    }
  }
  function renderMeasuresOnMap() {
    if(!app.measureLayer)return;
    app.measureLayer.clearLayers();
    for(const measure of app.boot.measures)for(const placement of measure.placements||[]){
      if(!placement.location)continue;
      const color=measure.enabled&&placement.enabled?"#c198ff":"#687a78";
      L.circleMarker([placement.location[1],placement.location[0]],{radius:5,color,fillColor:color,fillOpacity:.7,weight:1,renderer:L.canvas()}).bindTooltip(`${escapeHtml(measure.name)} · ${escapeHtml(placement.road_name||"Kartenpunkt")}`).addTo(app.measureLayer);
    }
  }
  function renderSensors() {
    if (!app.sensorLayer) return;
    app.sensorLayer.clearLayers();
    for (const sensor of app.boot.detectors) {
      if (!sensor.location) continue;
      const icon = L.divIcon({className: "map-sensor-icon", iconSize: [19, 19], iconAnchor: [9, 9],
        html: `<span style="background:${sensorColor(sensor)};opacity:${sensor.enabled===false?.4:1}"></span>`});
      const marker = L.marker([sensor.location[1], sensor.location[0]], {icon, pane: "sensors", title: sensor.name || sensor.type});
      marker.bindPopup(`<div class="sensor-popup"><strong>${escapeHtml(sensor.name)}</strong><small>${escapeHtml(sensor.type)} · ${escapeHtml((sensor.measures||[]).join(", "))}</small><label><input type="checkbox" ${sensor.enabled===false?"":"checked"}> Aktiv</label><button type="button">Löschen</button></div>`);
      marker.on("popupopen",event=>{const popup=event.popup.getElement();popup.querySelector("input").onchange=e=>toggleSensor(sensor.id,e.target.checked);popup.querySelector("button").onclick=()=>deleteSensor(sensor.id);});
      marker.addTo(app.sensorLayer);
    }
  }
  function renderSensorList(){
    const sensors=app.boot.workspace?.sensors||[];
    $("#sensor-count").textContent=String(sensors.length);
    $("#sensor-list").innerHTML=sensors.length?sensors.map(sensor=>`<article class="sensor-card" data-id="${escapeHtml(sensor.id)}"><div><strong>${escapeHtml(sensor.name||sensor.type)}</strong><small>${escapeHtml(sensor.type)} · ${escapeHtml((sensor.measures||[]).join(", "))}</small><small>${sensor.location?`Standort ${Number(sensor.location[1]).toFixed(5)}, ${Number(sensor.location[0]).toFixed(5)}`:"Kein Standort"}</small></div><label><input type="checkbox" ${sensor.enabled===false?"":"checked"}> Aktiv</label><button class="button button-small sensor-show" type="button">Auf Karte</button><button class="button button-small button-danger sensor-delete" type="button">Löschen</button></article>`).join(""):'<div class="empty-note">Noch keine Sensoren platziert. Die Simulationsuhr ist fest integriert.</div>';
  }
  async function toggleSensor(id,enabled){
    try{await api("/api/sensors/toggle",{method:"POST",body:JSON.stringify({id,enabled})});await reloadWorkspace();renderSensors();renderSensorList();await refreshAfterCurrent();showToast(enabled?"Sensor aktiviert":"Sensor deaktiviert");}catch(error){showToast(error.message);renderSensorList();}
  }
  async function deleteSensor(id){
    try{await api("/api/sensors/delete",{method:"POST",body:JSON.stringify({id})});app.map?.closePopup();await reloadWorkspace();renderSensors();renderSensorList();await refreshAfterCurrent();showToast("Sensor gelöscht");}catch(error){showToast(error.message);}
  }
  function updateLegend() {
    const labels = app.mapMetric === "speed" ? [["#ef6260","< 15 km/h"],["#f08b5b","15–25 km/h"],["#d2be6f","25–35 km/h"],["#69cdb1","> 35 km/h"]] : app.mapMetric === "vc" ? [["#69cdb1","< 85 %"],["#d2be6f","85–100 %"],["#f08b5b","100–120 %"],["#ef6260","> 120 %"]] : [["#69cdb1","< 15 m"],["#d2be6f","15–50 m"],["#f08b5b","50–100 m"],["#ef6260","> 100 m"]];
    $("#map-legend").innerHTML = `<div class="legend-title">${app.mapMetric === "speed" ? "GESCHWINDIGKEIT" : app.mapMetric === "vc" ? "AUSLASTUNG · MODELL" : "RÜCKSTAU · MODELL"}</div>${labels.map(([color,label])=>`<div class="legend-row"><i class="legend-swatch" style="background:${color}"></i>${label}</div>`).join("")}<div class="legend-row" style="margin-top:8px"><i class="sensor-dot" style="width:7px;height:7px"></i>Synthetischer Detektor</div>`;
  }
  function renderRoutes() {
    if (!app.map) return;
    if (!app.routeLayers) {
      const groups = {sbahn:[],regional:[],tram:[],bus:[]};
      const names = {sbahn:"S-Bahn",regional:"Regionalbahn",tram:"Tram",bus:"Bus"};
      const colors = {sbahn:"#ef6251",regional:"#ad83e6",tram:"#f4a04f",bus:"#5faaff"};
      for (const route of app.boot.transit_routes || []) {
        const mode = ({s_bahn:"sbahn",r_bahn:"regional"})[String(route.mode||"").toLowerCase()] || String(route.mode||"bus").toLowerCase();
        if (groups[mode] && route.coordinates?.length > 1)
          groups[mode].push(route.coordinates.map(([lon,lat]) => [lat,lon]));
      }
      app.routeLayers = Object.fromEntries(Object.entries(groups).map(([mode,lines]) => {
        const layer = lines.length ? L.polyline(lines,{color:colors[mode],weight:2.7,opacity:.85,renderer:L.canvas()}) : null;
        layer?.bindTooltip(`${names[mode]} · ${lines.length} Linien`);
        return [mode,layer];
      }));
    }
    for (const [mode,layer] of Object.entries(app.routeLayers)) {
      if (!layer) continue;
      const checked = $("#layer-"+mode)?.checked;
      if (checked && !app.map.hasLayer(layer)) layer.addTo(app.map);
      else if (!checked && app.map.hasLayer(layer)) app.map.removeLayer(layer);
    }
  }
  function renderSignals() {
    if (!app.signalLayer || !app.map) return;
    const outages = app.current?.affected_lsa_signals || [];
    app.signalLayer.setOutages(outages);
    $("#lsa-count").textContent = `${app.boot.lsa_signals?.length || 0}${outages.length ? ` · ${outages.length} gestört` : ""}`;
    const checked = $("#layer-lsa").checked;
    if (checked && !app.map.hasLayer(app.signalLayer)) app.signalLayer.addTo(app.map);
    else if (!checked && app.map.hasLayer(app.signalLayer)) app.map.removeLayer(app.signalLayer);
  }

  function renderBootstrap() {
    $("#active-event-count").textContent = app.eventsEnabled ? app.boot.events.reduce((sum,e)=>sum+(e.enabled?(e.scope==="area"?1:(e.placements||[]).filter(p=>p.enabled!==false).length):0),0) : 0;
    $("#events-enabled").checked = app.eventsEnabled;
    const stats = app.boot.network_stats;
    $("#source-status").textContent = stats.source_status;
    $("#source-meta").textContent = stats.synthetic ? "Karte: schematisch · Verkehr: synthetisch" : `OSM-Datenstand ${stats.osm_base || "lokaler Auszug"} · Verkehr: synthetisch`;
    $("#network-meta").textContent = `${stats.links.toLocaleString("de-DE")} gerichtete Links · ${stats.nodes.toLocaleString("de-DE")} Knoten`;
    $("#lsa-count").textContent=String(app.boot.lsa_signals?.length||0);
    renderEventList(); renderStrategyList(); renderMeasures(); if (!app.map) initMap(); else renderEventsOnMap(); renderSensors(); renderSensorList(); renderMeasuresOnMap(); renderRoutes(); renderSignals(); refreshEventMini();
  }

  function formatHourLabel(minute) {
    if (minute >= 360 && minute < 600) return "Morgendliche Hauptverkehrszeit";
    if (minute >= 600 && minute < 900) return "Normalverkehrszeit";
    if (minute >= 900 && minute < 1140) return "Nachmittägliche Hauptverkehrszeit";
    return "Abendliche Schwachverkehrszeit";
  }

  async function refreshState() {
    if (app.busy || !app.boot) return;
    app.busy = true;
    try {
      const chosen = app.selectedStrategy || "";
      const strategyArg = app.strategyMode === "auto" ? "" : `&strategy_id=${encodeURIComponent(chosen)}`;
      const url = `/api/state?minute=${app.minute}&strategy=${app.strategyMode}&events=${app.eventsEnabled?1:0}&map_case=${app.mapCase}&compact_map=1${strategyArg}`;
      app.current = await api(url);
      app.metricIndex = new Map((app.current.map_metrics?.links || []).map(x => [x.id, x]));
      renderState();
    } catch (error) { showToast(error.message); }
    finally { app.busy = false; }
  }
  async function refreshAfterCurrent() {
    while (app.busy) await new Promise(resolve=>setTimeout(resolve,30));
    await refreshState();
  }

  function renderState() {
    $("#sim-time-label").textContent = minutesToTime(app.minute);
    $("#fullscreen-clock").textContent = minutesToTime(app.minute);
    $("#time-slider").value = String(Math.floor(app.minute / 5) * 5);
    $("#time-caption").textContent = `${minutesToTime(app.minute)} · ${formatHourLabel(app.minute)}`;
    refreshRoadStyle(); renderKpis(); renderDetections(); refreshEventMini(); renderStrategyControls(); renderEventsOnMap(); renderSignals();
    $("#model-note").textContent = `${app.current.model}. Nachfragegang, Kapazitätsannahmen, Shuttlelinien und Messwerte sind synthetisch; Straßenverläufe stammen aus ${app.boot.network_stats.synthetic ? "einem Beispieldatensatz" : "OpenStreetMap"}. Die Linklast summiert Flüsse über alle Straßenlinks und zählt Fahrzeuge mehrfach; sie ist keine reale Verkehrszählung. Die Nachfrageindizes zeigen die Verkehrsmittelwahl relativ zur Basis (100). Die ÖPNV-Auslastung setzt modellierte Nachfrage und Platzangebot ins Verhältnis.`;
  }

  function renderKpis() {
    const data = app.current;
    const current = data[app.mapCase] || data.managed;
    $("#kpi-grid").innerHTML = metrics.map(([key,name,unit,icon,direction]) => {
      const value = current[key];
      const b = data.baseline[key], e = data.event_only[key], m = data.managed[key];
      const delta = Number(m) - Number(b);
      const improvement = direction === 0 ? 0 : delta * direction;
      const cls = !direction || Math.abs(delta) < .05 ? "" : (improvement > 0 ? "delta-good" : "delta-bad");
      const digits=key==="travel_time"?2:1;
      const format=x=>Number(x).toLocaleString("de-DE",{minimumFractionDigits:key==="travel_time"?2:0,maximumFractionDigits:digits});
      return `<article class="kpi-card"><div class="kpi-top"><span>${name}</span><span class="kpi-icon">${icon}</span></div><div class="kpi-value">${format(value)}<span class="kpi-unit">${unit}</span></div><div class="kpi-compare"><span>Basis<b>${format(b)}</b></span><span>Ereignis<b>${format(e)}</b></span><span>${app.current.strategy_active?"Strategie aktiv":"Strategie aus"}</span><b class="${cls}">${format(m)}${Math.abs(delta)>.05?` · ${delta>0?"+":""}${delta.toFixed(digits)}`:""}</b></div></article>`;
    }).join("");
  }

  function renderDetections() {
    const hits=app.current?.trigger_readings||[];
    $("#detection-count").textContent=String(hits.length);
    $("#detection-list").innerHTML=hits.length?hits.map(r=>`<div class="detection-card confirmed"><strong>${escapeHtml(r.sensor_name)} · ${escapeHtml(r.property)}</strong><small>${r.property==="Uhrzeit"?minutesToTime(r.value):escapeHtml(r.value)}${r.unit?` ${escapeHtml(r.unit)}`:""} ${escapeHtml(r.operator)} ${r.property==="Uhrzeit"?minutesToTime(r.threshold):escapeHtml(r.threshold)}<br>Grenzwert der Strategie: ${escapeHtml(r.strategy_name)}</small></div>`).join(""):'<div class="empty-note">Kein Auslöse-Grenzwert überschritten.</div>';
  }

  function refreshEventMini() {
    const events=app.current?.active_events||[];
    $("#event-mini").innerHTML=events.length?`<strong>Aktuelle Ereignisse</strong><br>${events.map(e=>escapeHtml(e.name)).join("<br>")}`:'<span>Standardlauf · derzeit kein Ereignis</span>';
  }

  function renderStrategyControls() {
    const controls = $("#strategy-controls");
    controls.classList.add("hidden");
    const active = !!app.current?.strategy_active;
    $("#strategy-status").textContent = app.strategyMode === "auto"
      ? (active ? `${app.current?.active_strategies?.length||1} Strategie(n) aktiv` : "Automatik wartet")
      : (active ? "Manuell aktiv" : "Manuell aus");
    $("#strategy-auto").classList.toggle("active", app.strategyMode === "auto");
    $("#strategy-toggle").textContent = active ? "Strategie deaktivieren" : "Strategie aktivieren";
  }

  function renderEventList() {
    const list = $("#event-list"); if (!list) return;
    const count=app.boot.events.reduce((sum,item)=>sum+(item.placements||[]).length,0);
    $("#event-count-label").textContent = `${app.boot.events.length} Typen · ${count} Platzierungen`;
    list.innerHTML = app.boot.events.length ? app.boot.events.map((event) => {
      const open=app.expandedEvent===event.id;
      const placements=(event.placements||[]).map((p,index)=>`<div class="event-placement-row"><input type="checkbox" data-placement-enabled="${escapeHtml(event.id)}" data-placement-id="${escapeHtml(p.id)}" ${p.enabled!==false?"checked":""} title="Platzierung aktivieren"><button type="button" data-placement-focus="${escapeHtml(event.id)}" data-placement-id="${escapeHtml(p.id)}">${escapeHtml(p.road_name||`Ort ${index+1}`)}</button><input type="time" data-placement-time="${escapeHtml(event.id)}" data-placement-id="${escapeHtml(p.id)}" value="${minutesToTime(p.start??event.start)}" title="Beginn"><input type="number" min="5" max="1440" step="5" data-placement-duration="${escapeHtml(event.id)}" data-placement-id="${escapeHtml(p.id)}" value="${Number(p.duration??event.duration)}" title="Dauer in Minuten"><button type="button" data-placement-delete="${escapeHtml(event.id)}" data-placement-id="${escapeHtml(p.id)}" title="Platzierung löschen">×</button></div>`).join("");
      return `<div class="event-template ${event.id===app.selectedEvent?"selected":""}"><div class="event-template-head"><input type="checkbox" data-event-enabled="${escapeHtml(event.id)}" ${event.enabled!==false?"checked":""} title="Ereignistyp aktivieren"><button type="button" data-event-open="${escapeHtml(event.id)}" aria-expanded="${open}"><strong>${escapeHtml(event.name)}</strong><small>${escapeHtml(event.category||"Unplanbar")} · ${event.scope==="area"?"Nordraum":`${(event.placements||[]).length} Platzierung(en)`}</small></button><span>${open?"⌃":"⌄"}</span></div><div class="event-placement-panel ${open?"":"hidden"}">${event.scope==="area"?'<div class="empty-note">Gilt für ganz Nord-Potsdam.</div>':`${placements||'<div class="empty-note">Noch keine Platzierung auf der Karte.</div>'}<button type="button" class="button button-small" data-event-place="${escapeHtml(event.id)}">＋ Platzierung hinzufügen</button>`}</div></div>`;
    }).join("") : '<div class="empty-note">Noch keine Ereignistypen. Über „Ereignistyp“ hinzufügen oder eine Projektdatei laden.</div>';
    $$('[data-event-open]').forEach(button=>button.onclick=()=>{const id=button.dataset.eventOpen;app.expandedEvent=app.expandedEvent===id?null:id;editEvent(id);});
    $$('[data-event-enabled]').forEach(input=>input.onchange=async()=>{try{await api("/api/events/toggle",{method:"POST",body:JSON.stringify({id:input.dataset.eventEnabled,enabled:input.checked})});await reloadWorkspace();renderBootstrap();await refreshAfterCurrent();}catch(e){input.checked=!input.checked;showToast(e.message);}});
    $$('[data-placement-enabled]').forEach(input=>input.onchange=async()=>{try{await api("/api/events/toggle",{method:"POST",body:JSON.stringify({id:input.dataset.placementEnabled,placement_id:input.dataset.placementId,enabled:input.checked})});await reloadWorkspace();renderBootstrap();await refreshAfterCurrent();}catch(e){input.checked=!input.checked;showToast(e.message);}});
    $$('[data-event-place]').forEach(button=>button.onclick=()=>beginEventPlacement(button.dataset.eventPlace));
    $$('[data-placement-delete]').forEach(button=>button.onclick=async()=>{try{await api("/api/events/placements/delete",{method:"POST",body:JSON.stringify({event_id:button.dataset.placementDelete,id:button.dataset.placementId})});await reloadWorkspace();renderBootstrap();await refreshAfterCurrent();showToast("Platzierung gelöscht");}catch(e){showToast(e.message);}});
    $$('[data-placement-focus]').forEach(button=>button.onclick=()=>{const p=app.boot.events.find(x=>x.id===button.dataset.placementFocus)?.placements.find(x=>x.id===button.dataset.placementId);if(p?.location){setScreen("live");app.map?.flyTo([p.location[1],p.location[0]],15);}});
    $$('[data-placement-time],[data-placement-duration]').forEach(input=>input.onchange=async()=>{const eventId=input.dataset.placementTime||input.dataset.placementDuration;const id=input.dataset.placementId;const p=app.boot.events.find(x=>x.id===eventId)?.placements.find(x=>x.id===id);if(!p)return;const row=input.closest(".event-placement-row");try{await api("/api/events/placements/save",{method:"POST",body:JSON.stringify({event_id:eventId,id,start:timeToMinutes(row.querySelector('[data-placement-time]').value),duration:Number(row.querySelector('[data-placement-duration]').value),enabled:p.enabled})});await reloadWorkspace();renderBootstrap();await refreshAfterCurrent();}catch(e){showToast(e.message);}});
  }

  function editEvent(id) {
    const event = app.boot.events.find((x) => x.id === id); if (!event) return;
    app.selectedEvent = id; const form = $("#event-form");
    const scope=event.scope||({weather:"area",congestion:"road",signal:"radius",hybrid:"radius",bridge_closure:"bridge"}[event.type]||"area");
    form.elements.id.value = event.id; form.elements.name.value = event.name; form.elements.scope.value = scope; form.elements.category.value = ["Planbar","Teilweise planbar","Unplanbar"].includes(event.category)?event.category:"Unplanbar"; form.elements.description.value = event.description||event.cause||""; form.elements.start_time.value = minutesToTime(event.start); form.elements.duration.value = event.duration; form.elements.enabled.checked = !!event.enabled;
    const effects=event.effects||{}; for(const key of ["speed_pct","capacity_pct","demand_pct","transit_delay_min","bike_flow_pct","bike_speed_pct"])form.elements[key].value=effects[key]??0;
    form.elements.lanes_closed.value=effects.lanes_closed??"0"; form.elements.radius_m.value=event.radius_m||500;
    const observations=event.observations||{}; for(const key of ["temperature_c","precipitation_mm_h","road_state","lsa_status","communication_status"])form.elements[key].value=observations[key]??"";
    form.elements.lsa_impact.value=event.lsa_impact||"all";
    $("#event-radius-field").classList.toggle("hidden",scope!=="radius");
    $("#event-form-title").textContent = event.name; $("#delete-event").classList.remove("hidden");
    renderEventList(); setScreen("events");
  }
  function newEvent() {
    app.selectedEvent = null;
    const form = $("#event-form"); form.reset(); form.elements.id.value = ""; form.elements.start_time.value = minutesToTime(app.minute); form.elements.enabled.checked = true;
    $("#event-form-title").textContent = "Neuer Ereignistyp"; $("#event-radius-field").classList.add("hidden"); $("#delete-event").classList.add("hidden"); renderEventList();
  }
  async function saveEvent(event) {
    const result = await api("/api/events/save", {method:"POST",body:JSON.stringify(event)});
    await reloadWorkspace(); app.selectedEvent = result.event.id;app.expandedEvent=result.event.id; renderBootstrap(); await refreshAfterCurrent();
  }
  async function reloadWorkspace() {
    const response = await api("/api/workspace");
    app.boot = {...app.boot, workspace:response, events:response.events, measures:response.measures, strategies:response.strategies, detectors:[...(response.sensors||[]), ...app.boot.detectors.filter(s=>s.id==="TIME-001")]};
  }

  function renderRuleRows(kind, rules=[]) { const root=$(kind==="activation"?"#activation-rules":"#deactivation-rules"); if(!root)return; root.innerHTML=""; rules.forEach(rule=>addRuleRow(kind,rule)); }
  function addRuleRow(kind, rule={}) {
    const root=$(kind==="activation"?"#activation-rules":"#deactivation-rules");
    const sensors=app.boot.detectors.filter(s=>(s.measures||[]).length);
    if(!sensors.length)return;
    const sensor=sensors.find(s=>s.id===rule.sensor_id)||sensors[0];
    const row=document.createElement("div"); row.className="condition-row";
    row.innerHTML=`<select class="rule-sensor">${sensors.map(s=>`<option value="${escapeHtml(s.id)}" ${s.id===sensor.id?"selected":""}>${escapeHtml(s.name||s.id)} · ${escapeHtml(s.type)}</option>`).join("")}</select><select class="rule-property">${(sensor.measures||[]).map(p=>`<option ${p===rule.property?"selected":""}>${escapeHtml(p)}</option>`).join("")}</select><select class="rule-op">${[">=","<=",">","<","=","!="].map(o=>`<option ${o===(rule.operator||">=")?"selected":""}>${o}</option>`).join("")}</select><input class="rule-value" type="number" step="any" value="${escapeHtml(rule.value??0)}"><button type="button" class="rule-remove">×</button>`;
    const updateInput=()=>{const input=row.querySelector(".rule-value"); const isTime=row.querySelector(".rule-property").value==="Uhrzeit"; input.type=isTime?"time":"number"; input.value=isTime?minutesToTime(Number(rule.value??480)):String(rule.value??0);};
    row.querySelector(".rule-sensor").onchange=e=>{const s=sensors.find(x=>x.id===e.target.value);row.querySelector(".rule-property").innerHTML=s.measures.map(p=>`<option>${escapeHtml(p)}</option>`).join("");rule.value=undefined;updateInput();};
    row.querySelector(".rule-property").onchange=()=>{rule.value=undefined;updateInput();};
    row.querySelector(".rule-remove").onclick=()=>row.remove(); root.append(row); updateInput();
  }
  function collectRules(kind) { return $$(kind==="activation"?"#activation-rules .condition-row":"#deactivation-rules .condition-row").map(r=>({sensor_id:r.querySelector(".rule-sensor").value,property:r.querySelector(".rule-property").value,operator:r.querySelector(".rule-op").value,value:r.querySelector(".rule-value").type==="time"?timeToMinutes(r.querySelector(".rule-value").value):Number(r.querySelector(".rule-value").value)})); }
  function renderStrategyList() {
    const root = $("#strategy-list"); if (!root) return;
    root.innerHTML = app.boot.strategies.length ? app.boot.strategies.map((strategy) => `<div class="strategy-row ${strategy.id===app.selectedStrategy?"selected":""}" data-strategy-row="${escapeHtml(strategy.id)}"><div><strong>${escapeHtml(strategy.name)}</strong><small>${escapeHtml(strategy.description||"Kein Auslöser beschrieben")}<br>${(strategy.measure_ids||[]).length} Maßnahmen · ${strategy.enabled===false?"deaktiviert":"aktiviert"}</small></div><span class="strategy-priority">P${strategy.priority}</span></div>`).join("") : '<div class="empty-note">Noch keine Strategien. Über „Neue Strategie“ hinzufügen oder eine Projektdatei laden.</div>';
    $$('[data-strategy-row]').forEach((row) => row.addEventListener("click", () => editStrategy(row.dataset.strategyRow)));
    const side=$("#sidebar-strategies"); if(side){side.innerHTML=app.boot.strategies.length ? app.boot.strategies.map(s=>`<label class="sidebar-strategy"><input type="checkbox" data-strategy-enabled="${escapeHtml(s.id)}" ${s.enabled!==false?"checked":""}>${escapeHtml(s.name)}</label>`).join("") : '<div class="empty-note">Keine Strategien angelegt.</div>';$$('[data-strategy-enabled]').forEach(t=>t.onchange=async()=>{const s=app.boot.strategies.find(x=>x.id===t.dataset.strategyEnabled);const old=s.enabled;s.enabled=t.checked;try{const result=await api("/api/strategies/save",{method:"POST",body:JSON.stringify(s)});Object.assign(s,result.strategy);await refreshAfterCurrent();}catch(e){s.enabled=old;t.checked=old;showToast(e.message);}});}
  }
  function editStrategy(id) {
    const strategy = app.boot.strategies.find((x) => x.id === id); if (!strategy) return;
    app.selectedStrategy = id; const form = $("#strategy-form");
    for (const field of ["id","name","priority","description","expected_effect"]) form.elements[field].value = strategy[field] ?? "";
    renderRuleRows("activation",strategy.activation_rules||[]);renderRuleRows("deactivation",strategy.deactivation_rules||[]);$("#activation-logic").value=strategy.activation_logic||"AND";$("#deactivation-logic").value=strategy.deactivation_logic||"AND";
    form.elements.automatic.checked = !!strategy.automatic;
    renderStrategyMeasures(strategy.measure_ids || []); $("#strategy-form-title").textContent = strategy.name; $("#delete-strategy").classList.remove("hidden"); renderStrategyList(); setScreen("strategies");
  }
  function newStrategy() {
    app.selectedStrategy = null; const form = $("#strategy-form"); form.reset(); form.elements.id.value = ""; form.elements.priority.value = "5"; form.elements.automatic.checked = false;
    renderRuleRows("activation",[]); renderRuleRows("deactivation",[]); $("#activation-logic").value="AND"; $("#deactivation-logic").value="AND";
    renderStrategyMeasures([]); $("#strategy-form-title").textContent = "Neue Strategie"; $("#delete-strategy").classList.add("hidden"); renderStrategyList();
  }
  function renderStrategyMeasures(selected = []) {
    const root = $("#strategy-measures"); if (!root) return;
    const select=$("#measure-add-select"); if(select)select.innerHTML=app.boot.measures.filter(m=>!selected.includes(m.id)).map(m=>`<option value="${escapeHtml(m.id)}">${escapeHtml(m.name)} · ${escapeHtml(m.category)}</option>`).join("");
    root.innerHTML = selected.map(id=>app.boot.measures.find(m=>m.id===id)).filter(Boolean).map(measure => `<label class="measure-option"><input type="checkbox" name="measure_id" value="${escapeHtml(measure.id)}" checked> ${escapeHtml(measure.name)} <span style="color:#71827e">· ${escapeHtml(measure.placement_type||measure.category)}</span></label>`).join("");
    updateConflictNote(); $$("input[name='measure_id']").forEach((input) => input.addEventListener("change", updateConflictNote));
  }
  function updateConflictNote() {
    const ids = $$("input[name='measure_id']:checked").map((x) => x.value);
    const groups = {};
    for (const item of app.boot.measures.filter((x) => ids.includes(x.id))) if (item.conflict_group) groups[item.conflict_group] = (groups[item.conflict_group] || 0) + 1;
    const conflicts = Object.entries(groups).filter(([,n]) => n > 1).map(([group]) => group);
    const note = $("#conflict-note");
    note.textContent = conflicts.length ? `FB 10 · mögliche räumliche Maßnahmendopplung in ${conflicts.join(", ")}. Vor Aktivierung kürzen, ausschließen oder fachlich freigeben.` : "FB 10 · keine Konfliktgruppe in dieser Kombination markiert. Räumliche Ausschlüsse können in der Maßnahmendefinition ergänzt werden.";
    note.classList.toggle("warn", conflicts.length > 0);
  }
  function renderMeasures() {
    const root = $("#measure-list"); if (!root) return;
    root.innerHTML = app.boot.measures.length ? app.boot.measures.map((measure) => {
      const impact=measure.effects||{};const summary=[["Nachfrage",impact.demand_pct],["Kapazität",impact.capacity_pct],["Tempo",impact.speed_pct],["ÖPNV-Verspätung",impact.transit_delay_pct],["Kfz → ÖPNV",impact.car_to_transit_pct],["ÖPNV-Plätze",impact.transit_capacity_pct],["Radtempo",impact.bike_speed_pct]].filter(([,v])=>Number(v)).map(([k,v])=>`${k} ${v>0?"+":""}${v} %`).join(" · ")||"Keine Modellwirkung";
      const local=measure.scope!=="area";const open=app.expandedMeasure===measure.id;
      const placements=(measure.placements||[]).map((p,index)=>`<div class="measure-location-row"><input type="checkbox" data-measure-placement-enabled="${escapeHtml(measure.id)}" data-placement-id="${escapeHtml(p.id)}" ${p.enabled!==false?"checked":""}><button type="button" data-measure-focus="${escapeHtml(measure.id)}" data-placement-id="${escapeHtml(p.id)}">${escapeHtml(p.road_name||`Ort ${index+1}`)}</button><button type="button" data-measure-placement-delete="${escapeHtml(measure.id)}" data-placement-id="${escapeHtml(p.id)}" title="Platzierung löschen">×</button></div>`).join("");
      return `<article class="measure-item"><span class="measure-category">${escapeHtml(measure.category)}</span><h3>${escapeHtml(measure.name)}</h3><div class="measure-system">${escapeHtml(measure.system||"System nicht angegeben")} · ${escapeHtml(measure.scope==="area"?"Gebietsweit":measure.scope==="lsa"?"LSA-Knotenpunkt":measure.scope==="bridge"?"Brücke":measure.scope==="radius"?"Radius":"Straßenabschnitt")}</div><p>${escapeHtml(measure.effect||"")}</p><div class="measure-impact-line">${escapeHtml(summary)}</div><div class="measure-buttons"><label><input type="checkbox" data-measure-enabled="${escapeHtml(measure.id)}" ${measure.enabled!==false?"checked":""}> Verfügbar</label><button type="button" data-edit-measure="${escapeHtml(measure.id)}">Bearbeiten</button>${local?`<button type="button" data-expand-measure="${escapeHtml(measure.id)}">${open?"Orte schließen":"Orte anzeigen"} (${(measure.placements||[]).length})</button>`:""}</div>${local&&open?`<div class="measure-location-list">${placements||'<div class="empty-note">Noch keine Platzierung.</div>'}<button type="button" data-place-measure="${escapeHtml(measure.id)}">＋ Auf Karte platzieren</button></div>`:""}</article>`;
    }).join("") : '<div class="empty-note">Noch keine Maßnahmen. Über „Maßnahme“ hinzufügen oder eine Projektdatei laden.</div>';
    $$('[data-edit-measure]').forEach(button=>button.onclick=()=>editMeasure(button.dataset.editMeasure));
    $$('[data-expand-measure]').forEach(button=>button.onclick=()=>{app.expandedMeasure=app.expandedMeasure===button.dataset.expandMeasure?null:button.dataset.expandMeasure;renderMeasures();});
    $$('[data-place-measure]').forEach(button=>button.onclick=()=>beginMeasurePlacement(button.dataset.placeMeasure));
    $$('[data-measure-enabled],[data-measure-placement-enabled]').forEach(input=>input.onchange=async()=>{try{await api("/api/measures/toggle",{method:"POST",body:JSON.stringify({id:input.dataset.measureEnabled||input.dataset.measurePlacementEnabled,placement_id:input.dataset.placementId,enabled:input.checked})});await reloadWorkspace();renderMeasures();renderMeasuresOnMap();await refreshAfterCurrent();}catch(e){input.checked=!input.checked;showToast(e.message);}});
    $$('[data-measure-placement-delete]').forEach(button=>button.onclick=async()=>{try{await api("/api/measures/placements/delete",{method:"POST",body:JSON.stringify({measure_id:button.dataset.measurePlacementDelete,id:button.dataset.placementId})});await reloadWorkspace();renderMeasures();renderMeasuresOnMap();await refreshAfterCurrent();showToast("Maßnahmenort gelöscht");}catch(e){showToast(e.message);}});
    $$('[data-measure-focus]').forEach(button=>button.onclick=()=>{const p=app.boot.measures.find(x=>x.id===button.dataset.measureFocus)?.placements.find(x=>x.id===button.dataset.placementId);if(p?.location){setScreen("live");app.map?.flyTo([p.location[1],p.location[0]],15);}});
  }
  function editMeasure(id = null) {
    const existing=app.boot.measures.find(x=>x.id===id);const form=$("#measure-form");form.reset();
    form.elements.id.value=existing?.id||"";form.elements.name.value=existing?.name||"";
    const category=existing?.category||"Leistungsfähigkeit erhöhen";const select=form.elements.category;
    if(![...select.options].some(option=>option.value===category)){const option=document.createElement("option");option.textContent=category;select.append(option);}
    select.value=category;form.elements.scope.value=existing?.scope||"area";form.elements.system.value=existing?.system||"";form.elements.effect.value=existing?.effect||"";form.elements.enabled.checked=existing?.enabled!==false;
    form.elements.radius_m.value=existing?.radius_m||300;for(const key of measureEffectKeys)form.elements[key].value=existing?.effects?.[key]??0;
    $("#measure-radius-field").classList.toggle("hidden",form.elements.scope.value!=="radius");$("#measure-delete").classList.toggle("hidden",!existing);$("#measure-form-title").textContent=existing?existing.name:"Neue Maßnahme";$("#measure-dialog").showModal();
  }
  function beginMeasurePlacement(id){const measure=app.boot.measures.find(item=>item.id===id);if(!measure||measure.scope==="area"){showToast("Lokale Maßnahme wählen");return;}if(!app.map){showToast("Karte ist noch nicht bereit");return;}app.measurePlacementDraft={measure_id:id};setScreen("live");app.map.getContainer().style.cursor="crosshair";$("#map-hint").textContent=`Kartenpunkt für ${measure.name} wählen`;$("#map-hint").classList.add("active");showToast("Jetzt auf die Karte klicken");}

  function formToEvent(form) {
    const effects={lanes_closed:form.elements.lanes_closed.value};
    for(const key of ["speed_pct","capacity_pct","demand_pct","transit_delay_min","bike_flow_pct","bike_speed_pct"])effects[key]=Number(form.elements[key].value);
    const observations={};for(const key of ["temperature_c","precipitation_mm_h","road_state","lsa_status","communication_status"])if(form.elements[key].value!=="")observations[key]=Number(form.elements[key].value);
    return {id:form.elements.id.value || undefined,name:form.elements.name.value.trim(),category:form.elements.category.value,description:form.elements.description.value.trim(),scope:form.elements.scope.value,radius_m:Number(form.elements.radius_m.value),start:timeToMinutes(form.elements.start_time.value),duration:Number(form.elements.duration.value),enabled:form.elements.enabled.checked,effects,observations,lsa_impact:form.elements.lsa_impact.value};
  }
  function savedRuns() {
    try { const runs=JSON.parse(localStorage.getItem("trafficdesk.runs")||"[]"); return Array.isArray(runs) ? runs.slice(-5) : []; }
    catch { return []; }
  }
  async function saveProjectFile() {
    const project=await api("/api/project/export");
    project.comparisons=savedRuns();
    project.settings={events_enabled:app.eventsEnabled};
    const blob=new Blob([JSON.stringify(project,null,2)],{type:"application/json"});
    const url=URL.createObjectURL(blob);
    const link=document.createElement("a"); link.href=url; link.download="verkehrsmanagement-projekt.json";
    document.body.append(link); link.click(); link.remove(); setTimeout(()=>URL.revokeObjectURL(url),1000);
    showToast("Projektdatei gespeichert");
  }
  async function loadProjectDocument(project) {
    if (project.comparisons !== undefined && (!Array.isArray(project.comparisons) || project.comparisons.length>1000)) throw new Error("Ungültige Vergleichsläufe in der Projektdatei.");
    pause();
    while (app.busy) await new Promise(resolve=>setTimeout(resolve,30));
    await api("/api/project/import",{method:"POST",body:JSON.stringify(project)});
    localStorage.setItem("trafficdesk.runs",JSON.stringify((project.comparisons||[]).slice(-5)));
    app.selectedRunIds=[];app.expandedRunIds=[];
    app.eventsEnabled=project.settings?.events_enabled!==false;
    localStorage.setItem("trafficdesk.events_enabled",String(app.eventsEnabled));
    app.boot=await api("/api/bootstrap");
    app.selectedEvent=null; app.selectedStrategy=null; app.selectedMeasure=null; app.eventId="";app.expandedEvent=null;app.expandedMeasure=null;
    app.sensorDraft=null; app.eventPlacementDraft=null; app.measurePlacementDraft=null;
    if(app.map)app.map.getContainer().style.cursor="";
    $("#map-hint").classList.remove("active");
    renderBootstrap(); newEvent(); newStrategy(); renderScenarioComparison(); setScreen("live");
    await refreshState();
    showToast("Projekt geladen");
  }
  function bindEvents() {
    $("#project-save").addEventListener("click",async()=>{try{await saveProjectFile();}catch(e){showToast(e.message);}});
    $("#project-load").addEventListener("click",()=>$("#project-file").click());
    $("#project-file").addEventListener("change",async(event)=>{const file=event.target.files?.[0];if(!file)return;try{await loadProjectDocument(JSON.parse(await file.text()));}catch(e){showToast(`Datei konnte nicht geladen werden: ${e.message}`);}finally{event.target.value="";}});
    $$(".nav-item").forEach((button) => button.addEventListener("click", () => setScreen(button.dataset.screen)));
    $("#events-enabled").addEventListener("change",async(event)=>{app.eventsEnabled=event.target.checked;localStorage.setItem("trafficdesk.events_enabled",String(app.eventsEnabled));renderBootstrap();await refreshAfterCurrent();});
    ["layer-lsa","layer-sbahn","layer-regional","layer-tram","layer-bus"].forEach(id=>$("#"+id).addEventListener("change",()=>{if(id==="layer-lsa")renderSignals();else renderRoutes();}));
    const toggleSidebar=()=>{$(".app-shell").classList.toggle("sidebar-collapsed");setTimeout(()=>app.map?.invalidateSize(),180);};
    $("#sidebar-close").addEventListener("click",toggleSidebar);
    $("#sidebar-reopen").addEventListener("click",toggleSidebar);
    $("#map-fullscreen").addEventListener("click",()=>{$(".app-shell").classList.toggle("map-fullscreen");$("#map-fullscreen").textContent=$(".app-shell").classList.contains("map-fullscreen")?"✕":"⛶";setTimeout(()=>app.map?.invalidateSize(),180);});
    $("#fullscreen-play").addEventListener("click",()=>togglePlay());
    $("#fullscreen-speed").addEventListener("click",()=>{const x=$("#speed-select");const opts=["1","2","4","8"];x.value=opts[(opts.indexOf(x.value)+1)%opts.length];$("#fullscreen-speed").textContent=x.value+"×";if(app.running){pause();play();}});
    $("#record-scenario").addEventListener("click", recordScenario);
    $("#sensor-add-list").addEventListener("click",beginSensorPlacement);
    $("#sensor-list").addEventListener("change",event=>{const card=event.target.closest(".sensor-card");if(card&&event.target.matches("input[type=checkbox]"))toggleSensor(card.dataset.id,event.target.checked);});
    $("#sensor-list").addEventListener("click",event=>{const card=event.target.closest(".sensor-card");if(!card)return;if(event.target.closest(".sensor-delete"))deleteSensor(card.dataset.id);if(event.target.closest(".sensor-show")){const sensor=app.boot.workspace.sensors.find(s=>s.id===card.dataset.id);if(sensor?.location){setScreen("live");app.map.setView([sensor.location[1],sensor.location[0]],Math.max(app.map.getZoom(),15));}}});
    $("#scenario-comparison").addEventListener("click",handleComparisonClick);
    $("#chart-dialog-close").addEventListener("click",()=>$("#chart-dialog").close());
    $("#map-style").addEventListener("change", (event) => { Object.values(app.baseLayers || {}).filter(Boolean).forEach((layer) => app.map.removeLayer(layer)); if (app.baseLayers[event.target.value]) app.baseLayers[event.target.value].addTo(app.map).bringToBack(); app.map.invalidateSize(); });
    $("#strategy-auto").addEventListener("click", async () => { app.strategyMode = "auto"; await refreshState(); });
    $("#strategy-toggle").addEventListener("click", async () => { app.strategyMode = app.current?.strategy_active ? "0" : "1"; await refreshState(); });
    $("#map-metric").addEventListener("change", (event) => { app.mapMetric = event.target.value; refreshRoadStyle(); updateLegend(); });
    $("#sensor-toggle").addEventListener("click", (event) => { const button = event.currentTarget; button.classList.toggle("active"); if (button.classList.contains("active")) app.sensorLayer.addTo(app.map); else app.map.removeLayer(app.sensorLayer); });
    $("#time-slider").addEventListener("input", (event) => { app.minute = Number(event.target.value); renderState(); clearTimeout(app.sliderTimer); app.sliderTimer = setTimeout(refreshState, 160); });
    $("#play-button").addEventListener("click", togglePlay);
    $("#reset-button").addEventListener("click", async () => { pause(); app.minute = 0; await refreshState(); });
    $("#speed-select").addEventListener("change", () => { if (app.running) { pause(); play(); } });
    $("#new-event").addEventListener("click", () => { newEvent(); });
    $("#add-map-event").addEventListener("click", () => {const choices=app.boot.events.filter(e=>e.scope&&e.scope!=="area");if(!choices.length){showToast("Zuerst einen lokalen Ereignistyp speichern");setScreen("events");return;}if(choices.length===1){beginEventPlacement(choices[0].id);return;}$("#event-place-select").innerHTML=choices.map(e=>`<option value="${escapeHtml(e.id)}">${escapeHtml(e.name)}</option>`).join("");$("#event-place-dialog").showModal();});
    $("#event-place-confirm").addEventListener("click",event=>{event.preventDefault();const id=$("#event-place-select").value;$("#event-place-dialog").close();beginEventPlacement(id);});
    $("#event-form").elements.scope.addEventListener("change",()=>$("#event-radius-field").classList.toggle("hidden",$("#event-form").elements.scope.value!=="radius"));
    $("#add-sensor").addEventListener("click", beginSensorPlacement);
    $("#event-form").addEventListener("submit", async (event) => { event.preventDefault(); try { await saveEvent(formToEvent(event.currentTarget)); showToast("Ereignistyp gespeichert"); } catch (err) { showToast(err.message); } });
    $("#delete-event").addEventListener("click", async () => { const id = $("#event-form").elements.id.value; if (!id) return; try { await api("/api/events/delete",{method:"POST",body:JSON.stringify({id})}); app.selectedEvent=null;app.expandedEvent=null; await reloadWorkspace(); renderBootstrap(); await refreshAfterCurrent(); newEvent(); showToast("Ereignistyp gelöscht"); } catch(err) { showToast(err.message); } });
    $("#new-strategy").addEventListener("click", newStrategy);
    $("#add-activation-rule").onclick=()=>addRuleRow("activation"); $("#add-deactivation-rule").onclick=()=>addRuleRow("deactivation");
    $("#add-strategy-measure").onclick=()=>{const ids=$$("input[name='measure_id']:checked").map(x=>x.value);const id=$("#measure-add-select").value;if(id&&!ids.includes(id))ids.push(id);renderStrategyMeasures(ids);};
    $("#strategy-form").addEventListener("submit", async (event) => { event.preventDefault(); const f=event.currentTarget; const item={id:f.elements.id.value||undefined,name:f.elements.name.value.trim(),priority:Number(f.elements.priority.value),automatic:f.elements.automatic.checked,enabled:app.boot.strategies.find(x=>x.id===f.elements.id.value)?.enabled??true,description:f.elements.description.value.trim(),activation:"Sensorregeln",deactivation:"Sensorregeln",activation_logic:$("#activation-logic").value,deactivation_logic:$("#deactivation-logic").value,activation_rules:collectRules("activation"),deactivation_rules:collectRules("deactivation"),expected_effect:f.elements.expected_effect.value.trim(),event_types:$$("input[name='event_type']:checked",f).map(x=>x.value),measure_ids:$$("input[name='measure_id']:checked",f).map(x=>x.value)}; try { const result=await api("/api/strategies/save",{method:"POST",body:JSON.stringify(item)}); await reloadWorkspace(); app.selectedStrategy=result.strategy.id; renderStrategyList(); renderMeasures(); editStrategy(result.strategy.id); showToast("Strategie lokal gespeichert"); } catch(err){showToast(err.message);} });
    $("#delete-strategy").addEventListener("click", async () => { const id=$("#strategy-form").elements.id.value; try { await api("/api/strategies/delete",{method:"POST",body:JSON.stringify({id})}); await reloadWorkspace(); app.selectedStrategy=null; renderStrategyList(); newStrategy(); showToast("Strategie gelöscht"); }catch(err){showToast(err.message);} });
    $("#new-measure").addEventListener("click", () => editMeasure());
    $("#measure-cancel").addEventListener("click",()=>$("#measure-dialog").close());
    $("#measure-form").elements.scope.addEventListener("change",()=>$("#measure-radius-field").classList.toggle("hidden",$("#measure-form").elements.scope.value!=="radius"));
    $("#measure-form").addEventListener("submit",async(event)=>{event.preventDefault();const f=event.currentTarget;const effects={};for(const key of measureEffectKeys)effects[key]=Number(f.elements[key].value);const item={id:f.elements.id.value||undefined,name:f.elements.name.value.trim(),category:f.elements.category.value,scope:f.elements.scope.value,system:f.elements.system.value.trim(),effect:f.elements.effect.value.trim(),enabled:f.elements.enabled.checked,radius_m:Number(f.elements.radius_m.value),effects};try{const result=await api("/api/measures/save",{method:"POST",body:JSON.stringify(item)});$("#measure-dialog").close();await reloadWorkspace();app.expandedMeasure=result.measure.scope==="area"?null:result.measure.id;renderBootstrap();renderStrategyMeasures();await refreshAfterCurrent();showToast("Maßnahme gespeichert");}catch(e){showToast(e.message);}});
    $("#measure-delete").addEventListener("click",async()=>{const id=$("#measure-form").elements.id.value;if(!id)return;try{await api("/api/measures/delete",{method:"POST",body:JSON.stringify({id})});$("#measure-dialog").close();await reloadWorkspace();app.expandedMeasure=null;renderBootstrap();renderStrategyMeasures();await refreshAfterCurrent();showToast("Maßnahme gelöscht");}catch(e){showToast(e.message);}});
    $("#strategy-measures").addEventListener("change", updateConflictNote);
  }

  function beginEventPlacement(id) {
    const template=app.boot.events.find(item=>item.id===id);
    if(!template||template.scope==="area"){showToast("Lokalen Ereignistyp wählen");return;}
    if(!app.map){showToast("Karte ist noch nicht bereit");return;}
    app.eventPlacementDraft={event_id:id,start:template.start,duration:template.duration,enabled:true};
    setScreen("live");app.map.getContainer().style.cursor="crosshair";$("#map-hint").textContent=`Kartenpunkt für ${template.name} wählen`;$("#map-hint").classList.add("active");showToast("Jetzt auf die Karte klicken");
  }
  function beginSensorPlacement() {
    const choices=["Verkehrszählung Kfz", "Rad- und Fußverkehrszählung", "Radar / LiDAR", "Induktionsschleife", "Videodetektion / Kamera", "Bluetooth / WLAN-Reisezeit", "ÖPNV-Fahrgastzählung", "Wetter / Umwelt / Lärm", "Parkraumerfassung", "Intelligente LSA-Steuerung"];
    const select=$("#sensor-type-select"); select.innerHTML=choices.map(x=>`<option>${escapeHtml(x)}</option>`).join("");
    const dialog=$("#sensor-dialog"); dialog.showModal();
    $("#sensor-place-confirm").onclick=(e)=>{e.preventDefault(); const type=select.value; dialog.close(); placeSensorType(type);};
  }
  function placeSensorType(type) {
    const measures={"Verkehrszählung Kfz":["Verkehrsstärke","Geschwindigkeit"],"Rad- und Fußverkehrszählung":["Radverkehr","Fußverkehr"],"Radar / LiDAR":["Geschwindigkeit","Auslastung"],"Induktionsschleife":["Verkehrsstärke","Belegung"],"Videodetektion / Kamera":["Verkehrslage","Störung"],"Bluetooth / WLAN-Reisezeit":["Reisezeit","Reisegeschwindigkeit"],"ÖPNV-Fahrgastzählung":["Fahrgastzahl","Verspätung"],"Wetter / Umwelt / Lärm":["Temperatur","Niederschlag","Lärm"],"Parkraumerfassung":["Belegung","Parkdauer"],"Intelligente LSA-Steuerung":["Signalstatus","Heartbeat"]};
    app.sensorDraft={type,measures:measures[type]}; setScreen("live"); app.map.getContainer().style.cursor="crosshair"; $("#map-hint").textContent=type==="Intelligente LSA-Steuerung"?"Knotenpunkt wählen · wird auf geeigneten LSA-Knoten gesetzt":"Kartenpunkt für Sensor wählen"; $("#map-hint").classList.add("active"); showToast(type==="Intelligente LSA-Steuerung"?"Knotenpunkt anklicken; Sensor wird auf nächsten LSA-Knoten gesetzt":"Kartenposition für Sensor anklicken");
  }
  async function recordScenario() {
    const button=$("#record-scenario"), state=app.current;
    if(!state||button.disabled)return;
    if(savedRuns().length>=5){showToast("Maximal fünf Läufe. Zum Aufzeichnen zuerst einen Lauf löschen.");return;}
    const wasRunning=app.running;
    if(wasRunning)pause();
    button.disabled=true;
    const chosen=app.selectedStrategy||"";
    const strategyArg=app.strategyMode==="auto"?"":`&strategy_id=${encodeURIComponent(chosen)}`;
    const query=`strategy=${app.strategyMode}&events=${app.eventsEnabled?1:0}&map_case=summary${strategyArg}`;
    const selectValues = values => Object.fromEntries(metrics.map(([key]) => [key, values[key]]));
    const seenEvents = new Set(), seenStrategies = new Set();
    try{
      const series=[];
      for(let minute=0;minute<1440;minute+=60){
        button.textContent=`Aufzeichnen ${Math.round((minute+60)/1440*100)} %`;
        const sample=await api(`/api/state?minute=${minute}&${query}`);
        for (const event of sample.active_events || []) seenEvents.add(event.name);
        if (sample.strategy_active) {
          const applied = app.strategyMode === "1" ? [sample.selected_strategy] : sample.active_strategies;
          for (const strategy of applied || []) if (strategy) seenStrategies.add(strategy.name);
        }
        series.push({minute, values: selectValues(sample.managed)});
      }
      const eventNames = [...seenEvents], strategyNames = [...seenStrategies];
      const row = {id:Date.now(), event:eventNames.length > 1 ? `${eventNames.length} Ereignisse` : eventNames[0] || "Basis",
        strategy:strategyNames.length > 1 ? `${strategyNames.length} Strategien` : strategyNames[0] || "Keine Strategie",
        eventNames, strategyNames,
        values:selectValues(state.managed), minute:state.minute, series, modelVersion:2};
      const rows=savedRuns();rows.push(row);localStorage.setItem("trafficdesk.runs",JSON.stringify(rows));
      app.selectedRunIds.unshift(row.id);app.expandedRunIds.unshift(row.id);
      renderScenarioComparison();showToast("Tagesverlauf aufgezeichnet");
    }catch(error){showToast(`Aufzeichnung fehlgeschlagen: ${error.message}`);}
    finally{button.disabled=false;button.textContent="Lauf aufzeichnen";if(wasRunning)play();}
  }
  function renderScenarioComparison() {
    const rows=savedRuns(), target=$("#scenario-comparison");
    if(!rows.length){target.innerHTML='<span class="empty-note">Noch keine Vergleichsläufe aufgezeichnet.</span>';return;}
    app.selectedRunIds=app.selectedRunIds.filter(id=>rows.some(row=>row.id===id));
    const colors=["#63d5b0","#6ca9ff","#f5a85c","#c198ff","#f47772"];
    const ordered=[...rows].sort((a,b)=>{const ia=app.selectedRunIds.indexOf(a.id),ib=app.selectedRunIds.indexOf(b.id);return (ia<0?100+rows.indexOf(a):ia)-(ib<0?100+rows.indexOf(b):ib)});
    const legend=`<div class="comparison-legend">${rows.map((row,i)=>`<button type="button" class="run-chip ${app.selectedRunIds.includes(row.id)?"selected":""}" data-run="${row.id}" aria-pressed="${app.selectedRunIds.includes(row.id)}" title="${escapeHtml([...(row.eventNames || []), ...(row.strategyNames || [])].join(", "))}"><i style="background:${colors[i]}"></i><b>Lauf ${i+1}</b> ${escapeHtml(row.event)} · ${escapeHtml(row.strategy)}</button>`).join("")}</div>`;
    const selected=app.selectedRunIds.map(id=>rows.find(row=>row.id===id)).filter(Boolean);
    const charts=metrics.map(([key,title,unit])=>{
      const traces = selected.filter(row => key !== "transit_occupancy" || row.modelVersion === 2)
        .map(row => ({i:rows.indexOf(row), points:(row.series || [])
          .filter(point => point.values?.[key] != null)
          .map(point => [Number(point.minute), Number(point.values[key])])
          .filter(([minute,value]) => Number.isFinite(minute) && Number.isFinite(value))}))
        .filter(trace => trace.points.length > 1);
      if(!traces.length)return `<article class="comparison-chart"><h3>${title}</h3><span class="empty-note">Für diese Auswahl liegt keine vergleichbare Kurve vor.</span></article>`;
      const all=traces.flatMap(trace=>trace.points.map(p=>p[1]));let low=Math.min(...all),high=Math.max(...all);const pad=Math.max((high-low)*.08,Math.abs(high)*.01,.01);low-=pad;high+=pad;
      const x=minute=>42+minute/1380*536,y=value=>127-(value-low)/(high-low)*105;
      const grid=[0,1,2].map(n=>`<line x1="42" x2="578" y1="${22+n*52.5}" y2="${22+n*52.5}" stroke="#34464a" stroke-width="1"/>`).join("");
      const lines=traces.map(({i,points})=>`<polyline fill="none" stroke="${colors[i%colors.length]}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round" points="${points.map(([minute,value])=>`${x(minute).toFixed(1)},${y(value).toFixed(1)}`).join(" ")}"/>`).join("");
      return `<article class="comparison-chart"><div class="comparison-chart-head"><h3>${title} <small>${unit}</small></h3><button class="chart-expand icon-button" type="button" title="Graph vergrößern" aria-label="${title} vergrößern">⤢</button></div><svg viewBox="0 0 600 155" role="img" aria-label="Tagesverlauf ${title}">${grid}${lines}<text x="3" y="27">${high.toFixed(key==="travel_time"?2:1)}</text><text x="3" y="130">${low.toFixed(key==="travel_time"?2:1)}</text><text x="42" y="151">00:00</text><text x="172" y="151">06:00</text><text x="310" y="151">12:00</text><text x="449" y="151">18:00</text><text x="549" y="151">23:00</text></svg></article>`;
    }).join("");
    const details=ordered.map(row=>{const i=rows.indexOf(row),expanded=app.expandedRunIds.includes(row.id);return `<article class="run-detail"><div class="run-detail-head"><button class="run-expand" data-run="${row.id}" type="button" aria-expanded="${expanded}"><i style="background:${colors[i]}"></i><strong>Lauf ${i+1}</strong> ${escapeHtml(row.event)} · ${escapeHtml(row.strategy)} <span>${expanded?"⌃":"⌄"}</span></button><button class="run-csv button button-small" data-run="${row.id}" type="button">↓ CSV</button><button class="run-delete button button-small button-danger" data-run="${row.id}" type="button">Löschen</button></div>${expanded?`<div class="run-detail-body"><p>Aufgezeichnet um ${minutesToTime(row.minute||0)} · ${(row.series||[]).length} Stundenwerte</p>${metrics.map(([key,title,unit])=>`<span>${title}: <b>${row.values?.[key] == null ? "–" : Number(row.values[key]).toLocaleString("de-DE",{minimumFractionDigits:key==="travel_time"?2:0,maximumFractionDigits:key==="travel_time"?2:1})} ${unit}</b></span>`).join("")}</div>`:""}</article>`}).join("");
    const olderRuns = selected.some(row => row.modelVersion !== 2);
    const modelNote = olderRuns ? '<p class="empty-note">Ältere Läufe verwenden eine andere ÖPNV-Auslastung. Ihre Kurven für diese Kennzahl werden ausgelassen.</p>' : "";
    target.innerHTML=`${legend}${modelNote}${selected.length?`<div class="comparison-charts">${charts}</div>`:'<p class="empty-note">Läufe oben anklicken, um ihre Kurven gemeinsam anzuzeigen.</p>'}<div class="run-details">${details}</div>`;
  }
  function handleComparisonClick(event){
    const button=event.target.closest("button");if(!button)return;
    const id=Number(button.dataset.run),rows=savedRuns(),row=rows.find(item=>item.id===id);
    if(button.classList.contains("chart-expand")){const chart=button.closest(".comparison-chart");$("#chart-dialog-content").innerHTML=chart.outerHTML;$("#chart-dialog").showModal();return;}
    if(!row)return;
    if(button.classList.contains("run-chip")){app.selectedRunIds=app.selectedRunIds.includes(id)?app.selectedRunIds.filter(x=>x!==id):[id,...app.selectedRunIds];if(!app.expandedRunIds.includes(id))app.expandedRunIds.unshift(id);}
    if(button.classList.contains("run-expand")){app.expandedRunIds=app.expandedRunIds.includes(id)?app.expandedRunIds.filter(x=>x!==id):[id,...app.expandedRunIds];}
    if(button.classList.contains("run-delete")){localStorage.setItem("trafficdesk.runs",JSON.stringify(rows.filter(item=>item.id!==id)));app.selectedRunIds=app.selectedRunIds.filter(x=>x!==id);app.expandedRunIds=app.expandedRunIds.filter(x=>x!==id);showToast("Lauf gelöscht");}
    if(button.classList.contains("run-csv")){const keys=metrics.map(([key])=>key);const csv=["Uhrzeit;"+keys.join(";"),...(row.series||[]).map(p=>[minutesToTime(p.minute),...keys.map(key=>String(p.values?.[key]??"").replace(".",","))].join(";"))].join("\r\n");const blob=new Blob(["\ufeff",csv],{type:"text/csv;charset=utf-8"});const url=URL.createObjectURL(blob),link=document.createElement("a");link.href=url;link.download=`verkehrsmanagement-lauf-${rows.indexOf(row)+1}.csv`;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);return;}
    renderScenarioComparison();
  }
  function togglePlay() { if (app.running) pause(); else play(); }
  function play() {
    app.running = true; $("#play-button").innerHTML = "Ⅱ <span>Pausieren</span>";
    $("#fullscreen-play").textContent="Ⅱ";
    const speed = Number($("#speed-select").value || 1);
    app.playTimer = setInterval(async () => { if (app.busy) return; app.minute = (app.minute + 5) % 1440; await refreshState(); }, Math.max(120, 900 / speed));
  }
  function pause() { app.running = false; clearInterval(app.playTimer); $("#play-button").innerHTML = "▶ <span>Abspielen</span>"; $("#fullscreen-play").textContent="▶"; }

  async function start() {
    bindEvents();
    try {
      const health=await api("/api/health");
      app.sessionMode=!!health.session_mode;
      $("#operation-mode-label").textContent=app.sessionMode?"Online-Testbetrieb":"Lokaler Betrieb";
      if(app.sessionMode){
        const previous=localStorage.getItem("trafficdesk.hosted_project");
        if(previous){try{await api("/api/project/import",{method:"POST",body:previous});}catch(error){showToast(`Gespeicherten Arbeitsstand nicht geladen: ${error.message}`);}}
      }
      app.boot = await api("/api/bootstrap");
      renderBootstrap();
      newEvent();
      await refreshState();
      renderScenarioComparison();
    } catch (error) { $("#source-status").textContent = error.message; showToast("Server oder Straßennetz nicht verfügbar"); }
  }
  start();
})();
