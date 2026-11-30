// האלמנט של הפתיח שמשתנה לפי מספר הפרק: דוגמה גיאומטרית ניטרלית (קשת עם total נקודות, lit מהן דולקות, הראשונה בקצה הימני).
// החוזה מול series.js:
//   window.INTRO_SHAPE(total, lit, theme) מחזיר מחרוזת SVG.
//   .dr  = קו שנמשך בהדרגה (pathLength="1"; series.js מנפיש stroke-dashoffset)
//   .hf  = חלק "דולק": <g class="hf" data-x data-y> שמרכזו ב-(0,0); series.js מקפיץ אותו למקומו לפי הסדר
//   .rays = שכבת אור אופציונלית שעולה אחרי שהחלקים נדלקו
// כדי להחליף לאיור של הסדרה שלכם: מפרקים את קובץ ה-SVG לחלקים עם scripts/split_svg.py וכותבים פונקציה באותו חוזה
// (ראו references/graphics-engine.md). איור ממותג של הארגון נשמר בתיקיית העבודה, לא בסקיל.
window.INTRO_SHAPE = function (total, lit, th) {
  const W = 480, H = 130, n = Math.max(1, total | 0);
  const P0 = [24, H - 26], P1 = [W / 2, H - 96], P2 = [W - 24, H - 26];
  const at = u => [(1 - u) * (1 - u) * P0[0] + 2 * (1 - u) * u * P1[0] + u * u * P2[0], (1 - u) * (1 - u) * P0[1] + 2 * (1 - u) * u * P1[1] + u * u * P2[1]];
  let s = `<svg viewBox="0 0 ${W} ${H}" width="100%" style="overflow:visible;display:block" fill="none">`;
  s += `<g class="rays"><ellipse cx="${W / 2}" cy="${H - 60}" rx="${W * .46}" ry="46" fill="${th.accent}" opacity=".10"/></g>`;
  s += `<path class="dr" pathLength="1" stroke="${th.text}" stroke-opacity=".75" stroke-width="3.4" stroke-linecap="round" d="M${P0[0]} ${P0[1]} Q${P1[0]} ${P1[1]} ${P2[0]} ${P2[1]}"/>`;
  for (let i = 0; i < n; i++) {
    const u = n === 1 ? .5 : 1 - (.06 + .88 * i / (n - 1));          // הראשון בקצה הימני
    const [x, y] = at(u).map(v => +v.toFixed(1));
    if (i < lit) s += `<g class="hf" data-x="${x}" data-y="${y}"><circle r="13" fill="${th.accent}"/><circle r="5.5" fill="${th.soft}"/></g>`;
    else s += `<circle cx="${x}" cy="${y}" r="9" fill="${th.dark}" stroke="${th.text}" stroke-opacity=".42" stroke-width="3"/>`;
  }
  return s + '</svg>';
};
