// Offline-capable Bengaluru Ward & GPS Pin Map + High-Accuracy Geolocation + JPEG EXIF GPS reader

const BLR_BOUNDS = {
  minLat: 12.82,
  maxLat: 13.13,
  minLng: 77.48,
  maxLng: 77.79,
};

export function latLngToCanvas(lat, lng, width, height) {
  const x = ((lng - BLR_BOUNDS.minLng) / (BLR_BOUNDS.maxLng - BLR_BOUNDS.minLng)) * width;
  const y = height - ((lat - BLR_BOUNDS.minLat) / (BLR_BOUNDS.maxLat - BLR_BOUNDS.minLat)) * height;
  return { x, y };
}

export function canvasToLatLng(x, y, width, height) {
  const lng = BLR_BOUNDS.minLng + (x / width) * (BLR_BOUNDS.maxLng - BLR_BOUNDS.minLng);
  const lat = BLR_BOUNDS.minLat + ((height - y) / height) * (BLR_BOUNDS.maxLat - BLR_BOUNDS.minLat);
  return { lat: Number(lat.toFixed(6)), lng: Number(lng.toFixed(6)) };
}

export function findNearestWard(lat, lng, wards) {
  if (!wards || !wards.length) return "Indiranagar (Ward 80)";
  let best = wards[0];
  let bestDist = Infinity;
  for (const w of wards) {
    const d = Math.hypot(lat - w.lat, lng - w.lng);
    if (d < bestDist) {
      bestDist = d;
      best = w;
    }
  }
  return best.name;
}

export function captureBrowserGPS() {
  return new Promise((resolve, reject) => {
    if (!("geolocation" in navigator)) {
      reject(new Error("Geolocation unavailable in this browser."));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        resolve({
          lat: Number(pos.coords.latitude.toFixed(6)),
          lng: Number(pos.coords.longitude.toFixed(6)),
          accuracy_m: Math.round(pos.coords.accuracy || 15),
          source: "browser_gps_high_accuracy",
        });
      },
      (err) => reject(err),
      { enableHighAccuracy: true, timeout: 9000, maximumAge: 0 }
    );
  });
}

// Lightweight client-side EXIF GPS extractor for JPEG phone photos
export async function extractExifGpsFromFile(file) {
  try {
    const buf = await file.slice(0, 128 * 1024).arrayBuffer();
    const view = new DataView(buf);
    if (view.byteLength < 12 || view.getUint16(0) !== 0xffd8) return null;
    let offset = 2;
    while (offset + 4 < view.byteLength) {
      const marker = view.getUint16(offset);
      offset += 2;
      if (marker === 0xffe1) {
        if (view.getUint32(offset + 2) !== 0x45786966) return null; // "Exif"
        const tiff = offset + 8;
        const little = view.getUint16(tiff) === 0x4949;
        const u16 = (o) => view.getUint16(tiff + o, little);
        const u32 = (o) => view.getUint32(tiff + o, little);
        const rat = (o) => {
          const n = u32(o);
          const d = u32(o + 4);
          return d ? n / d : 0;
        };
        const ifd0 = u32(4);
        const entries = u16(ifd0);
        let gpsOff = null;
        for (let i = 0; i < entries; i++) {
          const e = ifd0 + 2 + i * 12;
          if (u16(e) === 0x8825) {
            gpsOff = u32(e + 8);
            break;
          }
        }
        if (!gpsOff) return null;
        const gCount = u16(gpsOff);
        let latRef = "N", lngRef = "E", latDms = null, lngDms = null;
        for (let i = 0; i < gCount; i++) {
          const e = gpsOff + 2 + i * 12;
          const tag = u16(e);
          const valOff = u32(e + 8);
          if (tag === 1) latRef = String.fromCharCode(view.getUint8(tiff + e + 8));
          if (tag === 2) latDms = [rat(valOff), rat(valOff + 8), rat(valOff + 16)];
          if (tag === 3) lngRef = String.fromCharCode(view.getUint8(tiff + e + 8));
          if (tag === 4) lngDms = [rat(valOff), rat(valOff + 8), rat(valOff + 16)];
        }
        if (latDms && lngDms) {
          let lat = latDms[0] + latDms[1] / 60 + latDms[2] / 3600;
          let lng = lngDms[0] + lngDms[1] / 60 + lngDms[2] / 3600;
          if (latRef === "S") lat = -lat;
          if (lngRef === "W") lng = -lng;
          if (lat !== 0 && lng !== 0) {
            return { lat: Number(lat.toFixed(6)), lng: Number(lng.toFixed(6)), source: "photo_exif_gps" };
          }
        }
        return null;
      } else if ((marker & 0xff00) !== 0xff00) {
        break;
      } else {
        offset += view.getUint16(offset);
      }
    }
  } catch {
    return null;
  }
  return null;
}

export function renderBengaluruMap(canvas, wards, pins, selectedPoint = null) {
  if (!canvas) return [];
  const rect = canvas.getBoundingClientRect();
  const width = Math.max(320, Math.round(rect.width || 600));
  const height = 330;
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");

  // Clean offline Bengaluru cartographic base
  ctx.fillStyle = "#ecfdf5";
  ctx.fillRect(0, 0, width, height);

  // Subtle lat/lng grid
  ctx.strokeStyle = "#d1fae5";
  ctx.lineWidth = 1;
  for (let gx = 0; gx < width; gx += 48) {
    ctx.beginPath();
    ctx.moveTo(gx, 0);
    ctx.lineTo(gx, height);
    ctx.stroke();
  }
  for (let gy = 0; gy < height; gy += 48) {
    ctx.beginPath();
    ctx.moveTo(0, gy);
    ctx.lineTo(width, gy);
    ctx.stroke();
  }

  // Outer Ring Road & Inner Ring Road schematic ellipses
  const center = latLngToCanvas(12.9716, 77.5946, width, height);
  ctx.strokeStyle = "#94a3b8";
  ctx.setLineDash([6, 4]);
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.ellipse(center.x + 15, center.y, width * 0.28, height * 0.34, 0, 0, Math.PI * 2);
  ctx.stroke();
  ctx.setLineDash([]);

  // Major arterial axes (Hosur Rd, Bellary Rd, Old Madras Rd, Mysore Rd)
  ctx.strokeStyle = "#cbd5e1";
  ctx.lineWidth = 2;
  const roads = [
    [[13.10, 77.59], [12.84, 77.66]],
    [[12.92, 77.49], [12.98, 77.76]],
  ];
  for (const [a, b] of roads) {
    const p1 = latLngToCanvas(a[0], a[1], width, height);
    const p2 = latLngToCanvas(b[0], b[1], width, height);
    ctx.beginPath();
    ctx.moveTo(p1.x, p1.y);
    ctx.lineTo(p2.x, p2.y);
    ctx.stroke();
  }

  // Ward labels
  ctx.font = "600 10px sans-serif";
  ctx.fillStyle = "#475569";
  for (const w of wards || []) {
    const p = latLngToCanvas(w.lat, w.lng, width, height);
    ctx.fillStyle = "rgba(15,118,110,0.18)";
    ctx.beginPath();
    ctx.arc(p.x, p.y, 10, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#334155";
    const shortName = w.name.split(" (")[0];
    ctx.fillText(shortName, p.x + 8, p.y + 3);
  }

  // Hazard pins
  const hitTargets = [];
  const colorByStatus = {
    pending_admin: "#dc2626",
    rework_required: "#dc2626",
    assigned: "#d97706",
    in_progress: "#7c3aed",
    pending_verification: "#0284c7",
    verified_closed: "#15803d",
  };

  for (const pin of pins || []) {
    const p = latLngToCanvas(pin.lat, pin.lng, width, height);
    const color = colorByStatus[pin.status] || "#0f766e";
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(p.x, p.y, 7, 0, Math.PI * 2);
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = "#ffffff";
    ctx.stroke();
    hitTargets.push({ x: p.x, y: p.y, r: 10, pin });
  }

  // Selected reporting pin
  if (selectedPoint && selectedPoint.lat && selectedPoint.lng) {
    const sp = latLngToCanvas(selectedPoint.lat, selectedPoint.lng, width, height);
    ctx.strokeStyle = "#0f172a";
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.arc(sp.x, sp.y, 12, 0, Math.PI * 2);
    ctx.stroke();
    ctx.fillStyle = "#0f172a";
    ctx.beginPath();
    ctx.arc(sp.x, sp.y, 4, 0, Math.PI * 2);
    ctx.fill();
  }

  return hitTargets;
}
