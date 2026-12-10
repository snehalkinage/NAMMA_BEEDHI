// Strict 3-language support: English (en), Kannada (kn), Hindi (hi)
// + Full-page chunked Read Aloud (Web Speech API) with offline phonetic fallback if OS lacks kn/hi TTS voice.

const TRANSLATIONS = {
  en: {
    brand_title: "Namma Beedhi",
    brand_sub: "Bengaluru Street Hazard & Verification Portal",
    hero_title: "My Area, My Problem — Reported, Tracked & Verified",
    hero_sub: "Spot a pothole, broken streetlight, garbage pile, or blocked drain in Bengaluru? Snap a GPS-stamped photo. AI filters false claims, Admin sets deadlines, Departments fix it, and Verifiers confirm completion.",
    track_label: "Track Any Complaint by Unique ID",
    track_placeholder: "e.g. BLR-2026-0101A1",
    track_btn: "Track ID",
    read_aloud: "Read Aloud",
    stop_reading: "Stop Audio",
    online: "Online",
    offline_mode: "Offline Mode",
    notifications: "Alerts",
    login_btn: "Login / Register",
    logout_btn: "Logout",
    tab_public: "City Feed & Map",
    tab_public_sub: "Live Bengaluru hazards & ID lookup",
    tab_citizen: "Citizen Portal",
    tab_citizen_sub: "Report hazard with AI + GPS",
    tab_admin: "Admin Control",
    tab_admin_sub: "Approve staff, assign & set SLA",
    tab_department: "Departments",
    tab_department_sub: "Allied BBMP / BESCOM / BWSSB",
    tab_verifier: "Verifier Audit",
    tab_verifier_sub: "Confirm work done or false claim",
    stat_verified: "AI-Verified Hazards",
    stat_in_progress: "Active / In Progress",
    stat_closed: "Verified & Closed",
    stat_suppressed: "False Claims Blocked",
    map_heading: "Bengaluru Offline Ward & Hazard Pin Map",
    filter_heading: "Filter & Search City Complaints",
    search_lbl: "Search ID / Ward / Officer",
    status_filter_lbl: "Status Filter",
    no_complaints_public: "No citizen complaints submitted yet. Log in as a Citizen to report the first street hazard.",
    no_complaints_mine: "You have not submitted any complaints yet. Use the form on the left to report a hazard.",
    report_title: "Report a Street Hazard (AI + Exact GPS)",
    my_complaints_heading: "My Submitted Complaints & AI Audit",
    cat_label: "Hazard Type",
    title_label: "Short Hazard Title",
    desc_label: "Describe the Street Problem",
    ward_label: "Bengaluru Ward",
    street_label: "Street / Landmark Address",
    photo_label: "Upload or Capture Hazard Photo (Selfies/Memes Auto-Blocked)",
    gps_btn: "Capture Exact GPS",
    submit_btn: "Verify with AI & Submit",
    status_pending_admin: "Pending Admin Assignment",
    status_assigned: "Assigned to Officer",
    status_in_progress: "Work In Progress",
    status_pending_verification: "Pending Verifier Audit",
    status_verified_closed: "Verified & Closed",
    status_rework_required: "Rework (False Claim Flagged)",
    status_ai_suppressed: "AI Suppressed (False/Invalid)",
    officer_lbl: "Assigned Officer",
    deadline_lbl: "Admin SLA Deadline",
    uploaded_lbl: "Uploaded At",
    gps_lbl: "Precise GPS",
    history_lbl: "Timestamped Action History",
    me_too: "Me Too (Still Broken)",
    view_details: "View History & Details",
    admin_approvals_heading: "Pending Department Staff & Verifier Approvals",
    admin_staffing_heading: "Allied Department Staffing & Vacancy Monitor",
    admin_oneshot_heading: "AI One-Shot Prototype Trainer (Teach New Hazard Pattern with 1 Image)",
    admin_queue_heading: "Admin Complaint Inspection & Officer Assignment",
    dept_roster_heading: "Aggregate Allied Departments & Staff Directory",
    dept_queue_heading: "Department Work Queue (With Admin-Set SLA Deadlines)",
    verifier_queue_heading: "Independent Field Verification Queue (Before vs. After Audit)",
  },
  kn: {
    brand_title: "ನಮ್ಮ ಬೀದಿ",
    brand_sub: "ಬೆಂಗಳೂರು ರಸ್ತೆ ಸಮಸ್ಯೆ ಮತ್ತು ಪರಿಶೀಲನಾ ಪೋರ್ಟಲ್",
    hero_title: "ನಮ್ಮ ಏರಿಯಾ, ನಮ್ಮ ಸಮಸ್ಯೆ — ದೂರು, ಟ್ರ್ಯಾಕ್ ಮತ್ತು ದೃಢೀಕರಣ",
    hero_sub: "ಬೆಂಗಳೂರಿನಲ್ಲಿ ಗುಂಡಿ, ಕೆಟ್ಟ ಬೀದಿ ದೀಪ, ಕಸದ ರಾಶಿ ಅಥವಾ ಚರಂಡಿ ಸಮಸ್ಯೆ ಕಂಡಿದೆಯೇ? GPS ಫೋಟೋ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ. AI ನಕಲಿ ದೂರು ತಡೆಯುತ್ತದೆ, ಅಧಿಕಾರಿಗಳು ಸರಿಪಡಿಸುತ್ತಾರೆ, ಪರಿಶೀಲಕರು ದೃಢೀಕರಿಸುತ್ತಾರೆ.",
    track_label: "ದೂರು ಸಂಖ್ಯೆಯಿಂದ (Complaint ID) ಟ್ರ್ಯಾಕ್ ಮಾಡಿ",
    track_placeholder: "ಉದಾ: BLR-2026-0101A1",
    track_btn: "ಹುಡುಕಿ",
    read_aloud: "ಗಟ್ಟಿಯಾಗಿ ಓದಿ",
    stop_reading: "ನಿಲ್ಲಿಸಿ",
    online: "ಆನ್‌ಲೈನ್",
    offline_mode: "ಆಫ್‌ಲೈನ್ ಮೋಡ್",
    notifications: "ಸೂಚನೆಗಳು",
    login_btn: "ಲಾಗಿನ್ / ನೋಂದಣಿ",
    logout_btn: "ಲಾಗ್‌ಔಟ್",
    tab_public: "ನಗರ ನಕ್ಷೆ & ದೂರುಗಳು",
    tab_public_sub: "ಬೆಂಗಳೂರು ನೇರ ದೂರು ಸ್ಥಿತಿ",
    tab_citizen: "ನಾಗರಿಕ ಪೋರ್ಟಲ್",
    tab_citizen_sub: "AI + GPS ಮೂಲಕ ದೂರು ಸಲ್ಲಿಸಿ",
    tab_admin: "ಆಡಳಿತ ನಿಯಂತ್ರಣ",
    tab_admin_sub: "ಸಿಬ್ಬಂದಿ ಅನುಮೋದನೆ & ಸಮಯ ನಿಗದಿ",
    tab_department: "ಇಲಾಖೆಗಳು",
    tab_department_sub: "BBMP / BESCOM / BWSSB",
    tab_verifier: "ಪರಿಶೀಲಕ (Verifier)",
    tab_verifier_sub: "ಕೆಲಸ ನಿಜವೋ ಸುಳ್ಳೋ ದೃಢೀಕರಿಸಿ",
    stat_verified: "AI ದೃಢೀಕೃತ ದೂರುಗಳು",
    stat_in_progress: "ಪ್ರಗತಿಯಲ್ಲಿದೆ",
    stat_closed: "ಪರಿಶೀಲಿಸಿ ಮುಕ್ತಾಯ",
    stat_suppressed: "ತಡೆಯಲಾದ ನಕಲಿ ದೂರು",
    map_heading: "ಬೆಂಗಳೂರು ಆಫ್‌ಲೈನ್ ವಾರ್ಡ್ ಮತ್ತು ಸಮಸ್ಯೆ ನಕ್ಷೆ",
    filter_heading: "ನಗರ ದೂರುಗಳನ್ನು ಹುಡುಕಿ ಮತ್ತು ಫಿಲ್ಟರ್ ಮಾಡಿ",
    search_lbl: "ದೂರು ಸಂಖ್ಯೆ / ವಾರ್ಡ್ / ಅಧಿಕಾರಿ ಹುಡುಕಿ",
    status_filter_lbl: "ಸ್ಥಿತಿ ಫಿಲ್ಟರ್",
    no_complaints_public: "ಇನ್ನೂ ಯಾವುದೇ ದೂರುಗಳು ದಾಖಲಾಗಿಲ್ಲ. ದೂರು ಸಲ್ಲಿಸಲು ನಾಗರಿಕ ಪೋರ್ಟಲ್‌ಗೆ ಲಾಗಿನ್ ಆಗಿ.",
    no_complaints_mine: "ನೀವು ಇನ್ನೂ ಯಾವುದೇ ದೂರುಗಳನ್ನು ಸಲ್ಲಿಸಿಲ್ಲ. ಎಡಭಾಗದ ಫಾರ್ಮ್ ಮೂಲಕ ದೂರು ಸಲ್ಲಿಸಿ.",
    report_title: "ರಸ್ತೆ ಸಮಸ್ಯೆ ವರದಿ ಮಾಡಿ (AI + ನಿಖರ GPS)",
    my_complaints_heading: "ನನ್ನ ದೂರುಗಳು ಮತ್ತು AI ಪರಿಶೀಲನೆ",
    cat_label: "ಸಮಸ್ಯೆಯ ವಿಧ",
    title_label: "ಸಂಕ್ಷಿಪ್ತ ಶೀರ್ಷಿಕೆ",
    desc_label: "ಸಮಸ್ಯೆಯ ವಿವರಣೆ",
    ward_label: "ಬೆಂಗಳೂರು ವಾರ್ಡ್",
    street_label: "ರಸ್ತೆ / ಗುರುತು ವಿಳಾಸ",
    photo_label: "ಸಮಸ್ಯೆಯ ಫೋಟೋ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ (ಸೆಲ್ಫಿ ಸ್ವೀಕರಿಸಲಾಗುವುದಿಲ್ಲ)",
    gps_btn: "ನಿಖರ GPS ಪಡೆಯಿರಿ",
    submit_btn: "AI ಪರಿಶೀಲಿಸಿ ಸಲ್ಲಿಸಿ",
    status_pending_admin: "ಆಡಳಿತ ನಿಯೋಜನೆ ಬಾಕಿ",
    status_assigned: "ಅಧಿಕಾರಿಗೆ ನಿಯೋಜಿಸಲಾಗಿದೆ",
    status_in_progress: "ಕೆಲಸ ನಡೆಯುತ್ತಿದೆ",
    status_pending_verification: "ಪರಿಶೀಲನೆ ಬಾಕಿ ಇದೆ",
    status_verified_closed: "ಪರಿಶೀಲಿಸಿ ಮುಕ್ತಾಯಗೊಂಡಿದೆ",
    status_rework_required: "ಮರುಕೆಲಸ ಅಗತ್ಯ (ಸುಳ್ಳು ಕ್ಲೈಮ್)",
    status_ai_suppressed: "AI ತಡೆಹಿಡಿದಿದೆ (ಅಮಾನ್ಯ)",
    officer_lbl: "ನಿಯೋಜಿತ ಅಧಿಕಾರಿ",
    deadline_lbl: "ಆಡಳಿತ ನಿಗದಿತ ಗಡುವು",
    uploaded_lbl: "ಅಪ್‌ಲೋಡ್ ಸಮಯ",
    gps_lbl: "ನಿಖರ GPS",
    history_lbl: "ಸಮಯ ಸಹಿತ ಕ್ರಿಯಾ ಇತಿಹಾಸ",
    me_too: "ನನಗೂ ತೊಂದರೆ ಇದೆ (+1)",
    view_details: "ಇತಿಹಾಸ ಮತ್ತು ವಿವರ ನೋಡಿ",
    admin_approvals_heading: "ಬಾಕಿ ಇರುವ ಇಲಾಖೆ ಸಿಬ್ಬಂದಿ ಮತ್ತು ಪರಿಶೀಲಕರ ಅನುಮೋದನೆಗಳು",
    admin_staffing_heading: "ಸಂಬಂಧಿತ ಇಲಾಖೆಗಳ ಸಿಬ್ಬಂದಿ ಮತ್ತು ಖಾಲಿ ಹುದ್ದೆಗಳ ಮಾಹಿತಿ",
    admin_oneshot_heading: "AI ಒನ್-ಶಾಟ್ ತರಬೇತಿ (1 ಫೋಟೋದಿಂದ ಹೊಸ ಮಾದರಿ ಕಲಿಸಿ)",
    admin_queue_heading: "ಆಡಳಿತ ದೂರು ಪರಿಶೀಲನೆ ಮತ್ತು ಅಧಿಕಾರಿ ನಿಯೋಜನೆ",
    dept_roster_heading: "ಎಲ್ಲಾ ಇಲಾಖೆಗಳು ಮತ್ತು ಅಧಿಕಾರಿಗಳ ಪಟ್ಟಿ",
    dept_queue_heading: "ಇಲಾಖೆಯ ಕೆಲಸದ ಪಟ್ಟಿ (ಆಡಳಿತ ನಿಗದಿತ ಗಡುವು ಸಹಿತ)",
    verifier_queue_heading: "ಸ್ವತಂತ್ರ ಕ್ಷೇತ್ರ ಪರಿಶೀಲನಾ ಪಟ್ಟಿ (ಮೊದಲು ಮತ್ತು ನಂತರದ ಫೋಟೋ)",
  },
  hi: {
    brand_title: "हमारा मोहल्ला (नम्मा बीदी)",
    brand_sub: "बेंगलुरु सड़क समस्या और सत्यापन पोर्टल",
    hero_title: "मेरा क्षेत्र, मेरी समस्या — रिपोर्ट, ट्रैक और सत्यापन",
    hero_sub: "बेंगलुरु में गड्ढा, खराब स्ट्रीट लाइट, कचरे का ढेर या जलभराव दिखा? GPS फोटो अपलोड करें। AI फर्जी शिकायतें रोकता है, एडमिन समय सीमा तय करता है और वेरिफायर काम की पुष्टि करते हैं।",
    track_label: "यूनिक शिकायत ID से ट्रैक करें",
    track_placeholder: "जैसे: BLR-2026-0101A1",
    track_btn: "खोजें",
    read_aloud: "बोलकर सुनाएं",
    stop_reading: "ऑडियो रोकें",
    online: "ऑनलाइन",
    offline_mode: "ऑफलाइन मोड",
    notifications: "सूचनाएं",
    login_btn: "लॉगिन / पंजीकरण",
    logout_btn: "लॉगआउट",
    tab_public: "शहर फ़ीड और मानचित्र",
    tab_public_sub: "बेंगलुरु लाइव समस्याएं",
    tab_citizen: "नागरिक पोर्टल",
    tab_citizen_sub: "AI + GPS से शिकायत दर्ज करें",
    tab_admin: "एडमिन नियंत्रण",
    tab_admin_sub: "स्टाफ मंजूरी और समय सीमा",
    tab_department: "विभाग पोर्टल",
    tab_department_sub: "BBMP / BESCOM / BWSSB",
    tab_verifier: "सत्यापनकर्ता (Verifier)",
    tab_verifier_sub: "सही काम या झूठा दावा जांचें",
    stat_verified: "AI सत्यापित शिकायतें",
    stat_in_progress: "कार्य प्रगति पर",
    stat_closed: "सत्यापित एवं बंद",
    stat_suppressed: "रोके गए झूठे दावे",
    map_heading: "बेंगलुरु ऑफलाइन वार्ड और समस्या मानचित्र",
    filter_heading: "शहर की शिकायतें खोजें और फ़िल्टर करें",
    search_lbl: "शिकायत ID / वार्ड / अधिकारी खोजें",
    status_filter_lbl: "स्थिति फ़िल्टर",
    no_complaints_public: "अभी तक कोई नागरिक शिकायत दर्ज नहीं हुई है। पहली सड़क समस्या दर्ज करने के लिए नागरिक पोर्टल में लॉगिन करें।",
    no_complaints_mine: "आपने अभी तक कोई शिकायत दर्ज नहीं की है। बाईं ओर के फ़ॉर्म से समस्या रिपोर्ट करें।",
    report_title: "सड़क समस्या दर्ज करें (AI + सटीक GPS)",
    my_complaints_heading: "मेरी दर्ज शिकायतें और AI जांच",
    cat_label: "समस्या का प्रकार",
    title_label: "संक्षिप्त शीर्षक",
    desc_label: "समस्या का पूरा विवरण",
    ward_label: "बेंगलुरु वार्ड",
    street_label: "सड़क / लैंडमार्क पता",
    photo_label: "समस्या की फोटो अपलोड करें (सेल्फी/मीम अस्वीकार)",
    gps_btn: "सटीक GPS प्राप्त करें",
    submit_btn: "AI जांच और सबमिट करें",
    status_pending_admin: "एडमिन असाइनमेंट बाकी",
    status_assigned: "अधिकारी को सौंपा गया",
    status_in_progress: "कार्य जारी है",
    status_pending_verification: "वेरिफायर जांच बाकी",
    status_verified_closed: "सत्यापित एवं पूर्ण",
    status_rework_required: "पुनः कार्य आवश्यक (झूठा दावा)",
    status_ai_suppressed: "AI द्वारा अवरुद्ध (अमान्य)",
    officer_lbl: "नियुक्त अधिकारी",
    deadline_lbl: "एडमिन द्वारा तय समय सीमा",
    uploaded_lbl: "अपलोड समय",
    gps_lbl: "सटीक GPS",
    history_lbl: "समय-मुद्रित कार्य इतिहास",
    me_too: "मुझे भी समस्या है (+1)",
    view_details: "इतिहास और विवरण देखें",
    admin_approvals_heading: "लंबित विभाग स्टाफ और वेरिफायर स्वीकृतियां",
    admin_staffing_heading: "संबद्ध विभाग स्टाफ और रिक्त पद स्थिति",
    admin_oneshot_heading: "AI वन-शॉट ट्रेनर (1 फोटो से नया पैटर्न सिखाएं)",
    admin_queue_heading: "एडमिन शिकायत निरीक्षण और अधिकारी नियुक्ति",
    dept_roster_heading: "सभी संबद्ध विभाग और अधिकारी निर्देशिका",
    dept_queue_heading: "विभाग कार्य सूची (एडमिन समय सीमा सहित)",
    verifier_queue_heading: "स्वतंत्र फील्ड सत्यापन सूची (पहले बनाम बाद की फोटो)",
  },
};

const SPEECH_LOCALES = { en: "en-IN", kn: "kn-IN", hi: "hi-IN" };
let currentLang = localStorage.getItem("nb_lang") || "en";
if (!TRANSLATIONS[currentLang]) currentLang = "en";

let cachedVoices = [];
let activeUtteranceSession = 0;

if ("speechSynthesis" in window) {
  const loadVoices = () => {
    cachedVoices = window.speechSynthesis.getVoices() || [];
  };
  loadVoices();
  window.speechSynthesis.onvoiceschanged = loadVoices;
}

export function getLang() {
  return currentLang;
}

export function setLang(lang) {
  if (!TRANSLATIONS[lang]) return;
  currentLang = lang;
  localStorage.setItem("nb_lang", lang);
}

export function t(key) {
  return (TRANSLATIONS[currentLang] && TRANSLATIONS[currentLang][key]) || TRANSLATIONS.en[key] || key;
}

export function statusLabel(status) {
  return t(`status_${status}`) || status;
}

// Offline phonetic transliteration fallback for Kannada & Devanagari when Windows/OS lacks kn-IN or hi-IN TTS voice
const KN_MAP = {
  "ಅ":"a","ಆ":"aa","ಇ":"i","ಈ":"ee","ಉ":"u","ಊ":"oo","ಋ":"ru","ಎ":"e","ಏ":"ae","ಐ":"ai","ಒ":"o","ಓ":"oo","ಔ":"au",
  "ಕ":"ka","ಖ":"kha","ಗ":"ga","ಘ":"gha","ಙ":"nga","ಚ":"cha","ಛ":"chha","ಜ":"ja","ಝ":"jha","ಞ":"nya",
  "ಟ":"ta","ಠ":"tha","ಡ":"da","ಢ":"dha","ಣ":"na","ತ":"tha","ಥ":"thha","ದ":"da","ಧ":"dha","ನ":"na",
  "ಪ":"pa","ಫ":"pha","ಬ":"ba","ಭ":"bha","ಮ":"ma","ಯ":"ya","ರ":"ra","ಲ":"la","ವ":"va","ಶ":"sha","ಷ":"sha","ಸ":"sa","ಹ":"ha","ಳ":"la",
  "ಾ":"aa","ಿ":"i","ೀ":"ee","ು":"u","ೂ":"oo","ೃ":"ru","ೆ":"e","ೇ":"ae","ೈ":"ai","ೊ":"o","ೋ":"oo","ೌ":"au",
  "ಂ":"m","ಃ":"h","್":"",
  "೦":"0","೧":"1","೨":"2","೩":"3","೪":"4","೫":"5","೬":"6","೭":"7","೮":"8","೯":"9",
};

const HI_MAP = {
  "अ":"a","आ":"aa","इ":"i","ई":"ee","उ":"u","ऊ":"oo","ऋ":"ri","ए":"e","ऐ":"ai","ओ":"o","औ":"au",
  "क":"ka","ख":"kha","ग":"ga","घ":"gha","ङ":"nga","च":"cha","छ":"chha","ज":"ja","झ":"jha","ञ":"nya",
  "ट":"ta","ठ":"tha","ड":"da","ढ":"dha","ण":"na","त":"ta","थ":"tha","द":"da","ध":"dha","न":"na",
  "प":"pa","फ":"pha","ब":"ba","भ":"bha","म":"ma","य":"ya","र":"ra","ल":"la","व":"va","श":"sha","ष":"sha","स":"sa","ह":"ha",
  "ा":"aa","ि":"i","ी":"ee","ु":"u","ू":"oo","ृ":"ri","े":"e","ै":"ai","ो":"o","ौ":"au",
  "ं":"n","ँ":"n","ः":"h","्":"","़":"",
  "०":"0","१":"1","२":"2","३":"3","४":"4","५":"5","६":"6","७":"7","८":"8","९":"9",
};

function transliterateIndicToPhonetic(text, map) {
  let out = "";
  const chars = Array.from(text);
  for (let i = 0; i < chars.length; i++) {
    const ch = chars[i];
    const next = chars[i + 1];
    if (map[ch] !== undefined) {
      let mapped = map[ch];
      // If consonant ends in inherent 'a' and followed by vowel sign or virama, strip trailing 'a'
      if (mapped.endsWith("a") && next && (next === "್" || next === "्" || "ಾಿೀುೂೃೆೇೈೊೋೌािीुूृेैोौ".includes(next))) {
        mapped = mapped.slice(0, -1);
      }
      out += mapped;
    } else {
      out += ch;
    }
  }
  return out;
}

function splitIntoSpeechChunks(text, maxLen = 155) {
  const cleaned = String(text || "")
    .replace(/[🔊⏹🗺️📸🛡️🚧✅⛔⚠⏳🔔👤📜👍➕📤🚩✕]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  if (!cleaned) return [];

  const rawParts = cleaned.split(/(?<=[.!?।|\n])\s+|(?:\s*•\s*)|(?:\s*—\s*)/).filter(Boolean);
  const chunks = [];
  let buf = "";
  for (const part of rawParts) {
    if ((buf + " " + part).trim().length <= maxLen) {
      buf = (buf ? buf + ". " : "") + part;
    } else {
      if (buf) chunks.push(buf);
      if (part.length <= maxLen) {
        buf = part;
      } else {
        // Hard wrap long fragment on word boundaries
        const words = part.split(" ");
        let wbuf = "";
        for (const w of words) {
          if ((wbuf + " " + w).trim().length <= maxLen) {
            wbuf = (wbuf ? wbuf + " " : "") + w;
          } else {
            if (wbuf) chunks.push(wbuf);
            wbuf = w;
          }
        }
        buf = wbuf;
      }
    }
  }
  if (buf) chunks.push(buf);
  return chunks;
}

function findVoiceForLang(langCode) {
  const voices = cachedVoices.length ? cachedVoices : (window.speechSynthesis.getVoices() || []);
  const target = SPEECH_LOCALES[langCode] || "en-IN";
  return (
    voices.find((v) => v.lang.toLowerCase() === target.toLowerCase()) ||
    voices.find((v) => v.lang.toLowerCase().startsWith(langCode.toLowerCase())) ||
    null
  );
}

export function stopSpeaking() {
  activeUtteranceSession += 1;
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
  const btn = document.getElementById("globalReadBtn");
  if (btn) {
    btn.classList.remove("speaking");
    btn.innerHTML = `🔊 <span>${t("read_aloud")}</span>`;
  }
}

export function speakText(text) {
  if (!("speechSynthesis" in window)) {
    alert("Text-to-speech is not supported in this browser.");
    return;
  }
  if (window.speechSynthesis.speaking) {
    stopSpeaking();
    return;
  }

  let matchedVoice = findVoiceForLang(currentLang);
  let spokenText = String(text || "");
  let speechLang = SPEECH_LOCALES[currentLang] || "en-IN";

  // If OS lacks a native Kannada or Hindi voice, transliterate Indic script so Windows/desktop TTS still reads every word aloud
  if (!matchedVoice && currentLang === "kn") {
    spokenText = transliterateIndicToPhonetic(spokenText, KN_MAP);
    matchedVoice = findVoiceForLang("en");
    speechLang = "en-IN";
  } else if (!matchedVoice && currentLang === "hi") {
    spokenText = transliterateIndicToPhonetic(spokenText, HI_MAP);
    matchedVoice = findVoiceForLang("en");
    speechLang = "en-IN";
  }

  const chunks = splitIntoSpeechChunks(spokenText);
  if (!chunks.length) return;

  activeUtteranceSession += 1;
  const sessionId = activeUtteranceSession;

  const btn = document.getElementById("globalReadBtn");
  if (btn) {
    btn.classList.add("speaking");
    btn.innerHTML = `⏹ <span>${t("stop_reading")}</span>`;
  }

  let idx = 0;
  const speakNext = () => {
    if (sessionId !== activeUtteranceSession || idx >= chunks.length) {
      if (sessionId === activeUtteranceSession) stopSpeaking();
      return;
    }
    const utter = new SpeechSynthesisUtterance(chunks[idx]);
    utter.lang = speechLang;
    if (matchedVoice) utter.voice = matchedVoice;
    utter.rate = 0.98;
    utter.onend = () => {
      idx += 1;
      speakNext();
    };
    utter.onerror = () => {
      idx += 1;
      speakNext();
    };
    window.speechSynthesis.speak(utter);
  };

  speakNext();
}
