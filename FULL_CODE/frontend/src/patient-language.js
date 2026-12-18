const options = ["en", "hi", "te"];
const key = "vitalfirst.patient-language";

export function patientLanguage() {
  try {
    const value = localStorage.getItem(key);
    return options.includes(value) ? value : "en";
  } catch {
    return "en";
  }
}

export function savePatientLanguage(value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Language preferences can still be used in this screen.
  }
}

export const portalText = {
  en: {
    language: "Language",
    home: "Patient portal",
    subtitle:
      "Register for an OPD visit, share how you feel, and see what happens next.",
    start: "Start OPD registration",
    resume: "Continue OPD registration",
    register: "Get an OPD token and tell the care team why you came in.",
    track: "Track my queue",
    trackHint:
      "Check your token, visit status, and wait estimate when available.",
    help: "Emergency assistance",
    helpHint:
      "If you need help now, go directly to the nearest nurse or emergency desk.",
    visits: "My visits",
    all: "View visit history",
    noVisits: "Your visits will appear here.",
    noActive: "You do not have an active visit.",
    now: "Current visit",
    symptoms: "Common symptoms",
    choices: [
      "Fever",
      "Cough",
      "Headache",
      "Stomach pain",
      "Nausea",
      "Dizziness",
    ],
    helpTitle: "Get immediate help",
    onsite:
      "At a hospital, tell the nearest nurse or emergency desk that you need help now. You can get help before registering.",
    offsite: "If you are in India and need emergency services, call 112.",
    call: "Call 112 in India",
    back: "Back",
  },
  hi: {
    language: "भाषा",
    home: "मरीज़ पोर्टल",
    subtitle: "ओपीडी के लिए पंजीकरण करें, अपने लक्षण बताएं और अगला कदम देखें।",
    start: "ओपीडी पंजीकरण शुरू करें",
    resume: "ओपीडी पंजीकरण जारी रखें",
    register: "ओपीडी टोकन लें और स्वास्थ्यकर्मी को अपनी परेशानी बताएं।",
    track: "अपनी कतार देखें",
    trackHint: "अपना टोकन, स्थिति और उपलब्ध अनुमानित प्रतीक्षा समय देखें।",
    help: "आपातकालीन सहायता",
    helpHint: "तुरंत सहायता के लिए पास की नर्स या आपातकालीन डेस्क पर जाएं।",
    visits: "मेरी मुलाकातें",
    all: "पिछली मुलाकातें देखें",
    noVisits: "आपकी मुलाकातें यहां दिखेंगी।",
    noActive: "आपकी कोई सक्रिय मुलाकात नहीं है।",
    now: "वर्तमान मुलाकात",
    symptoms: "सामान्य लक्षण",
    choices: ["बुखार", "खांसी", "सिरदर्द", "पेट दर्द", "मितली", "चक्कर"],
    helpTitle: "तुरंत सहायता लें",
    onsite:
      "अस्पताल में पास की नर्स या आपातकालीन डेस्क को तुरंत बताएं। सहायता के लिए पहले पंजीकरण करना ज़रूरी नहीं है।",
    offsite: "भारत में आपातकालीन सेवाओं के लिए 112 पर कॉल करें।",
    call: "भारत में 112 पर कॉल करें",
    back: "वापस",
  },
  te: {
    language: "భాష",
    home: "రోగి పోర్టల్",
    subtitle: "ఓపీడీ సందర్శనకు నమోదు చేసి, లక్షణాలను తెలిపి, తదుపరి దశను చూడండి.",
    start: "ఓపీడీ నమోదు ప్రారంభించండి",
    resume: "ఓపీడీ నమోదును కొనసాగించండి",
    register: "ఓపీడీ టోకెన్ తీసుకొని మీ సమస్యను వైద్య సిబ్బందికి తెలియజేయండి.",
    track: "నా క్యూ చూడండి",
    trackHint: "మీ టోకెన్, సందర్శన స్థితి, అందుబాటులో ఉన్న వేచి ఉండే సమయాన్ని చూడండి.",
    help: "అత్యవసర సహాయం",
    helpHint: "తక్షణ సహాయం కోసం దగ్గరలోని నర్సు లేదా అత్యవసర విభాగాన్ని సంప్రదించండి.",
    visits: "నా సందర్శనలు",
    all: "గత సందర్శనలను చూడండి",
    noVisits: "మీ సందర్శనలు ఇక్కడ కనిపిస్తాయి.",
    noActive: "ప్రస్తుతం మీకు ఓపీడీ సందర్శన లేదు.",
    now: "ప్రస్తుత సందర్శన",
    symptoms: "సాధారణ లక్షణాలు",
    choices: ["జ్వరం", "దగ్గు", "తలనొప్పి", "కడుపు నొప్పి", "వికారం", "తల తిరగడం"],
    helpTitle: "వెంటనే సహాయం పొందండి",
    onsite:
      "ఆసుపత్రిలో దగ్గరలోని నర్సుకు లేదా అత్యవసర విభాగానికి వెంటనే తెలియజేయండి. సహాయం పొందడానికి ముందుగా నమోదు అవసరం లేదు.",
    offsite: "భారతదేశంలో అత్యవసర సేవల కోసం 112కు కాల్ చేయండి.",
    call: "భారతదేశంలో 112కు కాల్ చేయండి",
    back: "వెనక్కి",
  },
};
