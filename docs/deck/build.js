// Builds the 7-slide deck (v3 data), then injects transitions and entrance animations.
// Usage: NODE_PATH=<node_modules with pptxgenjs, jszip> node build.js <out.pptx> <apply_theme.js>
// Numbers on the slides are measured on Dataset_2025_..._v3.xlsx; see docs/SLAYD_PLANI.md.
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const JSZip = require("jszip");
const [OUT, THEME_JS] = process.argv.slice(2);
const { applyTheme } = require(THEME_JS);

const THEME = {
  name: "Energy AI", headFontFace: "Calibri", bodyFontFace: "Calibri",
  colors: { dk1: "13262B", lt1: "FFFFFF", dk2: "0C2227", lt2: "EEF3F3", accent1: "0F7C72", accent2: "E08A1E",
    accent3: "5B6E73", accent4: "F2B44C", accent5: "5CC8BA", accent6: "B4443C", hlink: "0F7C72", folHlink: "5B6E73" },
};
const H = THEME.colors;
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.theme = { headFontFace: "Calibri", bodyFontFace: "Calibri" };
const C = pres.SchemeColor;
const INK = C.text1, WHITE = C.background1, PANEL = C.background2, DARK = C.text2;
const TEAL = C.accent1, AMBER = C.accent2, MUTED = C.accent3, GOLD = C.accent4, MINT = C.accent5;

for (const [name, bg, fg] of [["LIGHT", WHITE, INK], ["DARK", DARK, WHITE]]) {
  pres.defineSlideMaster({
    title: name, background: { color: name === "DARK" ? H.dk2 : H.lt1 },
    objects: [{ placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.62, w: 12.1, h: 0.8,
      fontSize: 34, bold: true, color: fg, align: "left", valign: "middle", margin: 0 }, text: "" } }],
    slideNumber: { x: 12.35, y: 7.02, w: 0.6, h: 0.3, fontSize: 11, color: MUTED, align: "right" },
  });
}

let n = 0;
// anim: [delayMs, effect] -> encoded in objectName and turned into <p:timing> afterwards
const nm = (anim) => (anim ? `anim-${anim[0]}-${anim[1]}-${++n}` : `el-${++n}`);
const text = (s, t, o, anim) => s.addText(t, { isTextBox: true, margin: 0, color: INK, fontSize: 16, valign: "top",
  ...o, objectName: nm(anim) });
const box = (s, o, anim, shape = "rect") => s.addShape(pres.shapes[shape === "rect" ? "ROUNDED_RECTANGLE" : shape],
  { ...(shape === "rect" ? { rectRadius: 0.1 } : {}), fill: { color: PANEL }, line: { type: "none" }, ...o, objectName: nm(anim) });
// shape with its own text: one object, so it animates as one unit
const card = (s, runs, o, anim) => s.addText(runs, { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.1,
  fill: { color: PANEL }, color: INK, fontSize: 15, valign: "top", align: "left", margin: 14, ...o, objectName: nm(anim) });
const r = (t, o = {}, br = true) => ({ text: t, options: { ...o, breakLine: br } });

function slide(layout, kicker, title, notes) {
  const s = pres.addSlide({ masterName: layout });
  text(s, kicker, { x: 0.6, y: 0.3, w: 8, h: 0.3, fontSize: 13, bold: true, color: layout === "DARK" ? GOLD : TEAL, charSpacing: 2 });
  s.addText(title, { placeholder: "title" });
  s.addNotes(notes);
  return s;
}
const chartBase = () => ({
  catAxisLabelColor: MUTED, valAxisLabelColor: MUTED, catAxisLabelFontSize: 12, valAxisLabelFontSize: 11,
  catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", dataLabelFontFace: "+mn-lt", legendFontFace: "+mn-lt",
  catGridLine: { style: "none" }, valGridLine: { color: "DDE5E6", size: 0.75 }, catAxisLineShow: false, valAxisLineShow: false,
});

// 1. Problem
{
  const s = slide("DARK", "1 · PROBLEM", "A binası 2025-də enerjini harada itirib?",
    "Açılış: 25 tapıntı (cədvəlin limiti), cəmi 37 907 kVt·saat, illik istehlakın 1,9 %-i. İsrafın yalnız təxminən 31 %-i adi iş saatlarındadır; qalanı gün boyu, səhər tezdən, axşam, gecə və qeyri-iş günlərindədir. Tarif 0,125 AZN/kVt·saat: təqdimatdan əvvəl təsdiqlənməlidir.");
  text(s, "37 907", { x: 0.6, y: 1.85, w: 4.6, h: 1.25, fontSize: 88, bold: true, color: GOLD }, [100, "up"]);
  text(s, "kVt·saat artıq istehlak, 25 tapıntı", { x: 0.62, y: 3.15, w: 4.8, h: 0.4, fontSize: 22, color: WHITE }, [180, "up"]);
  text(s, [r("1,9 %", { bold: true, color: MINT, fontSize: 30 }), r("illik istehlakdan", { color: WHITE }, false)],
    { x: 0.62, y: 3.95, w: 2.1, h: 0.9 }, [300, "up"]);
  text(s, [r("≈ 4 738 AZN", { bold: true, color: MINT, fontSize: 30 }), r("ildə (0,125 AZN/kVt·saat)", { color: WHITE }, false)],
    { x: 2.9, y: 3.95, w: 2.6, h: 0.9 }, [380, "up"]);
  text(s, "Günün hissəsinə görə artıq istehlak, MVt·saat", { x: 5.9, y: 1.7, w: 6.8, h: 0.35, fontSize: 15, bold: true, color: WHITE }, [350, "fade"]);
  s.addChart(pres.charts.BAR, [{ name: "MVt·saat",
    labels: ["İş saatları", "Bütün gün", "Qeyri-iş günü", "Səhər tezdən", "Axşam", "Gecə"],
    values: [11.7, 9.9, 7.5, 5.8, 2.5, 0.5] }],
    { ...chartBase(), x: 5.8, y: 2.1, w: 6.9, h: 3.7, barDir: "bar", catAxisOrientation: "maxMin", chartColors: [H.accent4],
      catAxisLabelColor: WHITE, catAxisLabelFontSize: 13, valAxisHidden: true, valGridLine: { style: "none" }, showValue: true,
      dataLabelColor: WHITE, dataLabelFontSize: 13, dataLabelFormatCode: "0.0", dataLabelPosition: "outEnd", barGapWidthPct: 45,
      showLegend: false, altText: "Günün hissəsinə görə artıq istehlak", objectName: nm([450, "wipe"]) });
  text(s, "Artığın yalnız 31 %-i adi iş saatlarındadır: avadanlıq lazım olmayanda da işləyir",
    { x: 0.6, y: 6.05, w: 12.1, h: 0.4, fontSize: 18, color: WHITE }, [900, "up"]);
  text(s, "[Komanda adı]  ·  [Üzvlər və rolları]", { x: 0.6, y: 6.85, w: 8, h: 0.3, fontSize: 13, color: MINT }, [1000, "fade"]);
}

// 2. Evidence
{
  const rows = fs.readFileSync(__dirname + "/proof.csv", "utf8").trim().split("\n").slice(1).map((l) => l.split(","));
  const labels = rows.map((x) => x[0]);
  const s = slide("LIGHT", "2 · SÜBUT", "4–8 avqust: gecə normaldır, gündüz yük sıçrayır",
    "Qrafik: 5 iş gününün saatlıq orta profili. Gecə (00:00–05:59) faktiki və gözlənilən xətt üst-üstədir, 06:00–19:59 arasında ayrılır. Hava həmin həftə daha isti idi (32 °C, əvvəlki həftə 29,5 °C), model temperaturu nəzərə alır. Model dəqiqliyi 15,0 % / +0,7 % modelin özünün israf kimi kənarlaşdırmadığı saatlarda ölçülüb və nikbin ola bilər; bütün saatlarda 18,5 % / +2,6 %. ASHRAE 14 həddi 30 % / ±10 %.");
  text(s, "Saatlıq orta yük, kVt·saat/saat, 4–8 avqust 2025 (5 iş günü)",
    { x: 0.6, y: 1.65, w: 8.2, h: 0.3, fontSize: 14, color: MUTED }, [100, "fade"]);
  s.addChart(pres.charts.LINE, [
    { name: "Faktiki", labels, values: rows.map((x) => +x[1]) },
    { name: "Gözlənilən (model)", labels, values: rows.map((x) => +x[2]) }],
    { ...chartBase(), x: 0.5, y: 2.0, w: 8.4, h: 4.6, chartColors: [H.accent2, H.accent1], lineSize: 3, lineDataSymbol: "none",
      showLegend: true, legendPos: "b", legendFontSize: 13, legendColor: INK, valAxisMinVal: 0, valAxisMaxVal: 1200,
      catAxisLabelFrequency: 3, altText: "Faktiki və gözlənilən saatlıq yük, 4–8 avqust 2025", objectName: nm([200, "wipe"]) });
  const ev = [
    ["7 092 kVt·saat", "5 iş günündə artıq (≈ 887 AZN)", AMBER],
    ["İnsan izah etmir", "Gündüz orta insan sayı 823; qonşu həftələrdə 842 və 804", TEAL],
    ["Gecə fərq yoxdur", "Problem avadanlığın gündüz rejimindədir, daimi yükdə deyil", TEAL],
    ["15,0 % · +0,7 %", "CV(RMSE) · NMBE, israfsız saatlar (hamısı: 18,5 · +2,6 %)", TEAL],
  ];
  ev.forEach(([big, small, col], i) => card(s, [r(big, { bold: true, fontSize: 22, color: col }), r(small, { fontSize: 14 }, false)],
    { x: 9.25, y: 1.65 + i * 1.27, w: 3.48, h: 1.15, margin: 10, valign: "middle" }, [700 + i * 90, "up"]));
}

// 3. Idea
{
  const s = slide("LIGHT", "3 · İDEYA", "İsraf gözətçisi: il sonunda yox, ilk günlərdə",
    "İdeya: eyni baza modeli sayğac məlumatı gəldikcə hər gün işləyir. v3 datasında təkrar sınaq: 25 tapıntıdan 17-si 0–2 təqvim günü ərzində aşkarlanıb, 3-ü daha gec, 5-i canlı rejimdə heç aşkarlanmayıb. Gündəlik avtomatik xidmət hələ qurulmayıb, bu 2025 datasında yoxlanmış konsepsiyadır.");
  const steps = [
    ["1", "Sayğac gəlir", "Saatlıq istehlak, temperatur, insan sayı"],
    ["2", "Gözlənti hesablanır", "Bu saatda bu bina nə qədər işlətməli idi?"],
    ["3", "Aydın artım tutulur", "Təsadüfi sıçrayış yox, əhəmiyyətli fərq"],
    ["4", "Xəbərdarlıq gedir", "Günün hissəsi, kVt·saat, avadanlıq, tövsiyə"],
  ];
  steps.forEach(([num, head, body], i) => {
    const x = 0.6 + i * 3.1;
    card(s, [r(num, { bold: true, fontSize: 30, color: i === 3 ? AMBER : TEAL }), r(head, { bold: true, fontSize: 18 }), r(body, { fontSize: 14, color: MUTED }, false)],
      { x, y: 1.75, w: 2.7, h: 1.95 }, [100 + i * 220, "up"]);
    if (i < 3) box(s, { x: x + 2.76, y: 2.6, w: 0.28, h: 0.24, fill: { color: MUTED } }, [220 + i * 220, "wipe"], "RIGHT_ARROW");
  });
  card(s, [r("Nümunə xəbərdarlıq (2025 datası, 4–8 avqust)", { bold: true, fontSize: 13, color: GOLD }),
    r("Uzadılmış iş qrafiki", { bold: true, fontSize: 22 }),
    r("Yük gözləniləndən +14 %, gecə saatları normaldır", { fontSize: 15 }),
    r("Yoxlayın: BMS iş qrafiki və əl ilə qoyulmuş istisna rejimləri", { fontSize: 15 }, false)],
    { x: 0.6, y: 4.1, w: 5.4, h: 2.65, fill: { color: DARK }, color: WHITE, margin: 18, paraSpaceAfter: 6 }, [1150, "up"]);
  text(s, "Nə yenidir", { x: 6.5, y: 4.1, w: 5, h: 0.4, fontSize: 20, bold: true }, [1300, "fade"]);
  const news = [
    ["Özünü aldatmayan baza", "şübhəli günlər çıxarılır ki, model israfı normal öyrənməsin"],
    ["İnsanı israfla qarışdırmır", "istirahət günü bina doludursa, onun yükü ayrıca hesablanır"],
    ["Sübutlu xəbərdarlıq", "rəqəm, müqayisə və insan sayı yoxlaması birlikdə gəlir"],
  ];
  news.forEach(([a, b], i) => text(s, [r(a, { bold: true, color: TEAL }), r(b, { fontSize: 15 }, false)],
    { x: 6.5, y: 4.65 + i * 0.72, w: 6.2, h: 0.62 }, [1400 + i * 100, "up"]));
}

// 4. Prototype
{
  const s = slide("LIGHT", "4 · PROTOTİP", "Yeni fayl verin, nəticə saniyələr içində",
    "Canlı nümayiş (reports/demo_script.md): faylı yüklə, göstəricilər və qrafik, tapıntı sətrinə klik, qənaət, XLSX yüklə. Müddət boş kompüterdə təxminən 10–15 s, yüklü kompüterdə daha uzun ola bilər. Ehtiyat: '2025 nümunə məlumatı ilə işlət' düyməsi.");
  card(s, [r("[Dashboard ekran görüntüsü]", { bold: true, fontSize: 20, color: MUTED }), r("faktiki vs gözlənilən qrafiki və tapıntılar cədvəli", { fontSize: 14, color: MUTED }, false)],
    { x: 0.6, y: 1.7, w: 8.1, h: 4.4, align: "center", valign: "middle", line: { color: MUTED, width: 1.5, dashType: "dash" } }, [100, "fade"]);
  const steps = [
    ["Fayl yüklənir", "XLSX və ya CSV, başlıq sətri avtomatik tapılır"],
    ["Model yerində öyrədilir", "həmin binanın öz datası ilə"],
    ["Tapıntılar açılır", "sətrə klik: dövr, qrafik, sübut, tövsiyə"],
    ["Cədvəl ixrac olunur", "rəsmi format, ən çox 25 sətir"],
  ];
  steps.forEach(([a, b], i) => {
    const y = 1.7 + i * 1.12;
    s.addText(String(i + 1), { shape: pres.shapes.OVAL, x: 9.05, y: y + 0.08, w: 0.52, h: 0.52, fill: { color: TEAL }, color: WHITE,
      bold: true, fontSize: 18, align: "center", valign: "middle", margin: 0, objectName: nm([350 + i * 180, "fade"]) });
    text(s, [r(a, { bold: true, fontSize: 18 }), r(b, { fontSize: 14, color: MUTED }, false)], { x: 9.75, y, w: 3.0, h: 1.0 }, [350 + i * 180, "up"]);
  });
  card(s, "python run_pipeline.py --input yeni_fayl.xlsx --output findings.xlsx",
    { x: 0.6, y: 6.35, w: 8.1, h: 0.55, fill: { color: DARK }, color: MINT, fontFace: "Courier New", fontSize: 12.5, valign: "middle", margin: 10 }, [1100, "wipe"]);
}

// 5. Savings
{
  const s = slide("LIGHT", "5 · QƏNAƏT", "Qənaət reaksiya sürətindən asılıdır",
    "Rəqəmi həmişə şərtlə deyin: eyni gün düzəliş edilsə 55 %, 2 iş günü ərzində 25 %. Hadisələrin çoxu qısadır, ona görə gecikmə qənaəti tez itirir. Necə ölçülüb: model yalnız keçmiş data ilə yenidən öyrədilib. Məhdudiyyət: 'həqiqi dövr' detektorun öz çıxışıdır, ona görə bu, nə qədər tez tapdığımızı göstərir, dövrlərin israf olduğunu sübut etmir.");
  text(s, "25 – 55 %", { x: 0.6, y: 1.65, w: 5.4, h: 1.2, fontSize: 72, bold: true, color: TEAL }, [100, "up"]);
  text(s, "düzəliş 2 iş günü ərzindən eyni günə qədər olarsa", { x: 0.62, y: 2.9, w: 5.5, h: 0.4, fontSize: 18, bold: true }, [200, "up"]);
  text(s, "9 436 – 20 719 kVt·saat ≈ 1 180 – 2 590 AZN ildə", { x: 0.62, y: 3.4, w: 5.4, h: 0.4, fontSize: 17 }, [300, "up"]);
  card(s, [r("Fərziyyələr", { bold: true, fontSize: 16 }),
    r("Xəbərdarlığa göstərilən müddətdə reaksiya verilir", { bullet: true }),
    r("Oxşar israf gələn il də təkrarlanır", { bullet: true }),
    r("Tarif 0,125 AZN/kVt·saat, sabit haqq daxil deyil", { bullet: true }, false)],
    { x: 0.6, y: 4.1, w: 5.4, h: 1.65, fontSize: 14, paraSpaceAfter: 3 }, [550, "up"]);
  card(s, [r("BMS qrafiki ilə hədəflənən: 16 304 kVt·saat", { bold: true, color: AMBER, fontSize: 16 }),
    r("səhər, axşam, gecə, qeyri-iş günü sətirləri; fərziyyədir, ölçülməyib", { fontSize: 13 }, false)],
    { x: 0.6, y: 5.95, w: 5.4, h: 0.9, margin: 10 }, [700, "up"]);
  text(s, "Qarşısı alınan pay, reaksiya müddətinə görə", { x: 6.5, y: 1.7, w: 6.2, h: 0.35, fontSize: 15, bold: true }, [350, "fade"]);
  s.addChart(pres.charts.BAR, [{ name: "Pay, %", labels: ["Eyni gün", "1 iş günü", "2 iş günü", "3 iş günü"], values: [54.7, 35.9, 24.9, 20.3] }],
    { ...chartBase(), x: 6.4, y: 2.15, w: 6.35, h: 4.6, barDir: "col", chartColors: [H.accent1], valAxisMinVal: 0, valAxisMaxVal: 65,
      valAxisHidden: true, valGridLine: { style: "none" }, showValue: true, dataLabelFormatCode: '0"%"', dataLabelPosition: "outEnd",
      dataLabelColor: INK, dataLabelFontSize: 16, barGapWidthPct: 55, showLegend: false,
      altText: "Reaksiya müddətinə görə qarşısı alınan pay", objectName: nm([500, "wipeUp"]) });
}

// 6. Deployment
{
  const s = slide("LIGHT", "6 · TƏTBİQ", "Yeni avadanlıq almadan, mövcud sayğacla",
    "Plan təklifdir, hələ sınaqdan keçirilməyib. Vurğu: yalnız saatlıq sayğac ixracı və temperatur kifayətdir. 14 fərqli fayl formatı variantı avtomatik testdən keçib; iki fərqli bina profili (18 600 və 27 900 m²) emal olunub.");
  const facts = [
    ["Giriş", "Saatlıq istehlak və temperatur; insan sayı ixtiyaridir"],
    ["Uyğunlaşma", "14 fayl formatı variantı və iki bina profili sınanıb"],
    ["Quraşdırma", "Adi kompüter, bir əmr, internetsiz işləyir"],
  ];
  facts.forEach(([a, b], i) => card(s, [r(a, { bold: true, fontSize: 20, color: TEAL }), r(b, {}, false)],
    { x: 0.6 + i * 4.1, y: 1.7, w: 3.9, h: 1.3 }, [100 + i * 100, "up"]));
  text(s, "Təklif olunan tətbiq planı", { x: 0.6, y: 3.35, w: 8, h: 0.4, fontSize: 20, bold: true }, [450, "fade"]);
  box(s, { x: 0.85, y: 4.14, w: 11.6, h: 0.05, rectRadius: 0, fill: { color: MUTED } }, [550, "wipe"]);
  const plan = [
    ["Qoşulma", "Sayğac ixracı və iş təqvimi sistemə verilir"],
    ["Pilot", "Həftəlik hesabat; mühəndis tapıntıları yerində yoxlayır"],
    ["Gündəlik gözətçi", "Avtomatik xəbərdarlıq, hər birinə məsul şəxs"],
    ["Miqyaslandırma", "Eyni kod digər dövlət binalarında, hər binanın öz bazası ilə"],
  ];
  plan.forEach(([a, b], i) => {
    const x = 0.6 + i * 3.1;
    box(s, { x: x + 0.05, y: 3.94, w: 0.45, h: 0.45, fill: { color: i === 3 ? AMBER : TEAL } }, [650 + i * 200, "fade"], "OVAL");
    text(s, [r(a, { bold: true, fontSize: 18 }), r(b, { fontSize: 14 }, false)], { x, y: 4.6, w: 2.75, h: 1.2 }, [700 + i * 200, "up"]);
  });
  card(s, [r("İstifadə olunan alətlər:  ", { bold: true }, false), r("Python, pandas, LightGBM, SciPy, Streamlit, Plotly, openpyxl, Claude Code (süni intellekt köməkçisi)", {}, false)],
    { x: 0.6, y: 6.2, w: 12.1, h: 0.6, valign: "middle", fontSize: 14 }, [1550, "up"]);
}

// 7. Limitations
{
  const s = slide("DARK", "7 · MƏHDUDİYYƏTLƏR", "Nəyi hələ bilmirik və növbəti addım",
    "Bu slaydı açıq deyin, münsiflər üçün etibar yaradır. Süni sınaqlar öz hazırladığımız hadisələrdir, rəsmi yoxlama deyil. Sonda: 'Təşəkkür edirik, suallarınız?'");
  text(s, "Məhdudiyyətlər", { x: 0.6, y: 1.7, w: 5.9, h: 0.4, fontSize: 20, bold: true, color: GOLD }, [100, "fade"]);
  const lim = [
    "Səbəb sayğacdan sübut olunmur, fərziyyədir",
    "25 tapıntıdan 5-i canlı rejimdə xəbərdarlıq vermir",
    "Dolu istirahət günlərinin hamısı israflıdırsa, həcm az görünür",
    "İlin çox hissəsini tutan israf normal kimi öyrənilə bilər",
    "Bir bina, bir il; doğru cavablar bizə məlum deyil",
  ];
  lim.forEach((t, i) => card(s, t, { x: 0.6, y: 2.25 + i * 0.78, w: 5.9, h: 0.66, fill: { color: WHITE, transparency: 92 }, color: WHITE, valign: "middle", margin: 10 }, [180 + i * 90, "up"]));
  text(s, "Növbəti addımlar", { x: 7.1, y: 1.7, w: 5.6, h: 0.4, fontSize: 20, bold: true, color: MINT }, [650, "fade"]);
  const next = [
    ["Yerində yoxlama", "tapıntıları texniki jurnal və avadanlıqla tutuşdurmaq"],
    ["Alt-sayğaclar", "çiller və ventilyasiya üzrə səbəbi təsdiqləmək"],
    ["Canlı pilot", "gündəlik rejimdə yalançı xəbərdarlıqları ölçmək"],
  ];
  next.forEach(([a, b], i) => text(s, [r(a, { bold: true, fontSize: 18, color: WHITE }), r(b, { fontSize: 15, color: MINT }, false)],
    { x: 7.1, y: 2.3 + i * 0.95, w: 5.6, h: 0.8 }, [750 + i * 140, "up"]));
  text(s, [r("Təşəkkür edirik", { bold: true, fontSize: 32, color: GOLD }), r("[Komanda adı]  ·  [Əlaqə / GitHub]", { fontSize: 15, color: WHITE }, false)],
    { x: 7.1, y: 5.35, w: 5.6, h: 1.1 }, [1300, "up"]);
}

// ---------- motion ----------
// Everything plays by itself on slide entry (no clicks), ease-out, ~0.5 s, staggered.
let tn;
const tgt = (spid) => `<p:tgtEl><p:spTgt spid="${spid}"/></p:tgtEl>`;
const show = (spid) => `<p:set><p:cBhvr><p:cTn id="${++tn}" dur="1" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst></p:cTn>${tgt(spid)}<p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst></p:cBhvr><p:to><p:strVal val="visible"/></p:to></p:set>`;
const filt = (spid, filter, dur) => `<p:animEffect transition="in" filter="${filter}"><p:cBhvr><p:cTn id="${++tn}" dur="${dur}"/>${tgt(spid)}</p:cBhvr></p:animEffect>`;
const move = (spid, attr, from, dur) => `<p:anim calcmode="lin" valueType="num"><p:cBhvr><p:cTn id="${++tn}" dur="${dur}" decel="100000" fill="hold"/>${tgt(spid)}<p:attrNameLst><p:attrName>${attr}</p:attrName></p:attrNameLst></p:cBhvr><p:tavLst><p:tav tm="0"><p:val><p:strVal val="${from}"/></p:val></p:tav><p:tav tm="100000"><p:val><p:strVal val="#${attr}"/></p:val></p:tav></p:tavLst></p:anim>`;
const EFFECTS = {
  fade: [10, 0, (id) => filt(id, "fade", 500)],
  up: [42, 0, (id) => filt(id, "fade", 500) + move(id, "ppt_x", "#ppt_x", 600) + move(id, "ppt_y", "#ppt_y+.04", 600)],
  wipe: [22, 8, (id) => filt(id, "wipe(left)", 800)],
  wipeUp: [22, 4, (id) => filt(id, "wipe(down)", 800)],
};
const TRANSITION = '<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"><mc:Choice xmlns:p14="http://schemas.microsoft.com/office/powerpoint/2010/main" Requires="p14"><p:transition spd="med" p14:dur="600"><p:fade/></p:transition></mc:Choice><mc:Fallback><p:transition spd="med"><p:fade/></p:transition></mc:Fallback></mc:AlternateContent>';

function timing(xml) {
  const items = [];
  for (const m of xml.matchAll(/<p:cNvPr id="(\d+)" name="anim-(\d+)-(\w+)-\d+"/g)) {
    const isChart = xml.lastIndexOf("<p:graphicFrame", m.index) > xml.lastIndexOf("<p:sp>", m.index);
    items.push({ id: m[1], delay: +m[2], fx: m[3], isChart });
  }
  items.sort((a, b) => a.delay - b.delay);
  tn = 4;
  const effects = items.map((it, i) => {
    const [preset, sub, body] = EFFECTS[it.fx];
    const id = ++tn;
    return `<p:par><p:cTn id="${id}" presetID="${preset}" presetClass="entr" presetSubtype="${sub}" fill="hold" grpId="0" nodeType="${i ? "withEffect" : "afterEffect"}"><p:stCondLst><p:cond delay="${it.delay}"/></p:stCondLst><p:childTnLst>${show(it.id)}${body(it.id)}</p:childTnLst></p:cTn></p:par>`;
  }).join("");
  const bld = items.map((it) => it.isChart
    ? `<p:bldGraphic spid="${it.id}" grpId="0"><p:bldAsOne/></p:bldGraphic>`
    : `<p:bldP spid="${it.id}" grpId="0" animBg="1"/>`).join("");
  return `<p:timing><p:tnLst><p:par><p:cTn id="1" dur="indefinite" restart="never" nodeType="tmRoot"><p:childTnLst><p:seq concurrent="1" nextAc="seek"><p:cTn id="2" dur="indefinite" nodeType="mainSeq"><p:childTnLst><p:par><p:cTn id="3" fill="hold"><p:stCondLst><p:cond delay="indefinite"/><p:cond evt="onBegin" delay="0"><p:tn val="2"/></p:cond></p:stCondLst><p:childTnLst><p:par><p:cTn id="4" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>${effects}</p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn><p:prevCondLst><p:cond evt="onPrev" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:prevCondLst><p:nextCondLst><p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:nextCondLst></p:seq></p:childTnLst></p:cTn></p:par></p:tnLst><p:bldLst>${bld}</p:bldLst></p:timing>`;
}

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  const zip = await JSZip.loadAsync(fs.readFileSync(OUT));
  for (let i = 1; i <= 7; i++) {
    const path = `ppt/slides/slide${i}.xml`;
    const xml = await zip.file(path).async("string");
    zip.file(path, xml.replace("</p:sld>", () => TRANSITION + timing(xml) + "</p:sld>"));
  }
  for (const k of Object.keys(zip.files)) if (zip.files[k].dir) delete zip.files[k];
  fs.writeFileSync(OUT, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
})();
