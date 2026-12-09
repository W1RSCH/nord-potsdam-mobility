(() => {
  "use strict";
  const RAD = Math.PI / 180;
  const project = ([lon, lat]) => {
    const bounded = Math.max(-85.05112878, Math.min(85.05112878, lat));
    const sine = Math.sin(bounded * RAD);
    return [(lon + 180) * 256 / 360, (1 - Math.log((1 + sine) / (1 - sine)) / (2 * Math.PI)) * 128];
  };
  const RoadCanvas = L.Layer.extend({
    initialize(features, styleFor) {
      this._features = features.map(feature => {
        const lines = feature.geometry.type === "MultiLineString" ? feature.geometry.coordinates : [feature.geometry.coordinates];
        let west = Infinity, east = -Infinity, south = Infinity, north = -Infinity;
        const points = lines.map(line => line.map(point => {
          west = Math.min(west, point[0]); east = Math.max(east, point[0]);
          south = Math.min(south, point[1]); north = Math.max(north, point[1]);
          return project(point);
        }));
        return {feature, points, west, east, south, north};
      });
      this._styleFor = styleFor;
      this._frame = 0;
    },
    onAdd(map) {
      this._map = map;
      this._canvas = L.DomUtil.create("canvas", "traffic-roads-canvas");
      this._canvas.style.position = "absolute";
      this._canvas.style.pointerEvents = "none";
      map.getPanes().overlayPane.appendChild(this._canvas);
      map.on("moveend zoomend resize", this.redraw, this);
      this.redraw();
    },
    onRemove(map) {
      map.off("moveend zoomend resize", this.redraw, this);
      cancelAnimationFrame(this._frame);
      this._frame = 0;
      this._canvas.remove();
      this._map = null;
    },
    redraw() {
      if (!this._map || this._frame) return;
      this._frame = requestAnimationFrame(() => { this._frame = 0; this._draw(); });
    },
    _draw() {
      const map = this._map;
      if (!map || !map.getSize().x || !map.getSize().y) return;
      const size = map.getSize(), ratio = 1;
      const canvas = this._canvas;
      // The canvas lives in Leaflet's moving map pane. Its layer origin must
      // stay at zero; compensating for the pane offset shifts roads after a pan.
      L.DomUtil.setPosition(canvas, L.point(0, 0));
      canvas.style.width = `${size.x}px`; canvas.style.height = `${size.y}px`;
      const width = Math.ceil(size.x * ratio), height = Math.ceil(size.y * ratio);
      if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height; }
      const ctx = canvas.getContext("2d", {alpha:true});
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.clearRect(0, 0, size.x, size.y);
      const bounds = map.getBounds().pad(0.08), west = bounds.getWest(), east = bounds.getEast();
      const south = bounds.getSouth(), north = bounds.getNorth();
      const scale = 2 ** map.getZoom(), origin = map.getPixelOrigin();
      const groups = new Map();
      for (const road of this._features) {
        if (road.east < west || road.west > east || road.north < south || road.south > north) continue;
        const style = this._styleFor(road.feature);
        const key = `${style.color}|${style.weight}|${style.opacity}`;
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push(road);
      }
      ctx.lineCap = "round"; ctx.lineJoin = "round";
      for (const [key, roads] of groups) {
        const [color, weight, opacity] = key.split("|");
        ctx.strokeStyle = color; ctx.lineWidth = Number(weight); ctx.globalAlpha = Number(opacity);
        ctx.beginPath();
        for (const road of roads) for (const line of road.points) {
          if (!line.length) continue;
          ctx.moveTo(line[0][0] * scale - origin.x, line[0][1] * scale - origin.y);
          for (let i = 1; i < line.length; i++) ctx.lineTo(line[i][0] * scale - origin.x, line[i][1] * scale - origin.y);
        }
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }
  });
  window.RoadCanvas = RoadCanvas;

  const SignalCanvas = L.Layer.extend({
    initialize(signals) {
      this._points = signals.map(signal => ({id:signal.id, location:signal.location, projected:project(signal.location)}));
      this._outages = new Set();
      this._outageKey = "";
      this._frame = 0;
    },
    setOutages(ids) {
      const key = (ids || []).join("|");
      if (key === this._outageKey) return;
      this._outageKey = key;
      this._outages = new Set(ids || []);
      this.redraw();
    },
    onAdd(map) {
      this._map = map;
      this._canvas = L.DomUtil.create("canvas", "traffic-signals-canvas");
      this._canvas.style.position = "absolute";
      this._canvas.style.pointerEvents = "none";
      map.getPanes().overlayPane.appendChild(this._canvas);
      map.on("moveend zoomend resize", this.redraw, this);
      this.redraw();
    },
    onRemove(map) {
      map.off("moveend zoomend resize", this.redraw, this);
      cancelAnimationFrame(this._frame);
      this._frame = 0;
      this._canvas.remove();
      this._map = null;
    },
    redraw() {
      if (!this._map || this._frame) return;
      this._frame = requestAnimationFrame(() => { this._frame = 0; this._draw(); });
    },
    _draw() {
      const map = this._map, size = map.getSize(), canvas = this._canvas;
      if (!size.x || !size.y) return;
      L.DomUtil.setPosition(canvas, L.point(0, 0));
      canvas.style.width = `${size.x}px`;
      canvas.style.height = `${size.y}px`;
      if (canvas.width !== size.x || canvas.height !== size.y) {
        canvas.width = size.x;
        canvas.height = size.y;
      }
      const ctx = canvas.getContext("2d", {alpha:true});
      ctx.clearRect(0, 0, size.x, size.y);
      const bounds = map.getBounds().pad(.05), scale = 2 ** map.getZoom(), origin = map.getPixelOrigin();
      const radius = map.getZoom() >= 14 ? 4.5 : 3.2;
      ctx.strokeStyle = "#28302d";
      ctx.lineWidth = 1.4;
      for (const outage of [false, true]) {
        ctx.fillStyle = outage ? "#f05d67" : "#ffc86a";
        ctx.beginPath();
        for (const point of this._points) {
          if (this._outages.has(point.id) !== outage || !bounds.contains([point.location[1], point.location[0]])) continue;
          const x = point.projected[0] * scale - origin.x;
          const y = point.projected[1] * scale - origin.y;
          ctx.moveTo(x + radius, y);
          ctx.arc(x, y, radius, 0, Math.PI * 2);
        }
        ctx.fill();
        ctx.stroke();
      }
    }
  });
  window.SignalCanvas = SignalCanvas;
})();
