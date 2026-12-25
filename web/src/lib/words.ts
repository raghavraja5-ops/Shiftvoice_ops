import type { Lang } from './types'

/** Everything staff read, in their own language. */
const EN = {
  next: 'Next shift', today: 'Today', tomorrow: 'Tomorrow', coming: 'I’m coming', cant: 'I can’t come', said: 'You’re confirmed', checkin: 'Check in', working: 'Checked in', none: 'No shifts this week', off: 'Off',
  hisaab: 'Hisaab', due: 'so far this month', regular: 'Regular pay', extra: 'Extra shifts', advance: 'Advances', days: 'Shifts worked', talk: 'Talk to ShiftVoice', week: 'This week', askAdvance: 'Ask for an advance', waiting: 'Waiting', refused: 'Not approved', dayoff: 'Day off',
  sure: 'Can’t come', sureNote: 'Someone else will be called to cover it.', yesCant: 'Yes, I can’t come', back: 'Go back', amount: 'Amount in rupees', send: 'Send', sent: 'Sent to the manager', messages: 'Messages', noReply: 'No answer yet', covering: 'Covering', lang: 'Language', switch: 'Switch person',
  answer: 'Answer', decline: 'Decline', calling: 'is calling', connecting: 'Connecting', listening: 'Listening', thinking: 'Thinking', speaking: 'Speaking', end: 'End call', mute: 'Mute', unmute: 'Unmute', type: 'Type a message', yes: 'Yes, that’s right', saved: 'Saved', ended: 'Call ended', noMic: 'The microphone is off. You can type.',
  missed: 'We called you about this shift', callBack: 'Call me back', cantSaid: 'You said you can’t come', canNow: 'I can come after all', taken: 'Someone else is covering', alerts: 'Get calls when the app is closed', on: 'Turn on', ios: 'On iPhone: tap Share, then Add to Home Screen, and open ShiftVoice from there.', blocked: 'Notifications are blocked. Allow them for ShiftVoice in your phone’s settings.',
}
export type Words = typeof EN
export const WORDS: Record<Lang, Words> = {
  'en-IN': EN,
  'hi-IN': {
    next: 'अगली शिफ्ट', today: 'आज', tomorrow: 'कल', coming: 'मैं आऊँगा/आऊँगी', cant: 'नहीं आ पाऊँगा/पाऊँगी', said: 'आपका आना पक्का है', checkin: 'आ गए, हाज़िरी लगाइए', working: 'हाज़िरी लग गई', none: 'इस हफ़्ते कोई शिफ्ट नहीं', off: 'छुट्टी',
    hisaab: 'हिसाब', due: 'इस महीने अब तक', regular: 'पगार', extra: 'एक्स्ट्रा शिफ्ट', advance: 'एडवांस', days: 'कितनी शिफ्ट की', talk: 'ShiftVoice से बात करें', week: 'इस हफ़्ते', askAdvance: 'एडवांस माँगें', waiting: 'जवाब बाकी', refused: 'मंज़ूर नहीं', dayoff: 'छुट्टी मिली',
    sure: 'नहीं आ पाएँगे', sureNote: 'आपकी जगह किसी और को बुलाया जाएगा।', yesCant: 'हाँ, नहीं आ पाऊँगा/पाऊँगी', back: 'वापस', amount: 'कितने रुपये', send: 'भेजें', sent: 'मैनेजर को भेज दिया', messages: 'संदेश', noReply: 'अभी जवाब नहीं आया', covering: 'एक्स्ट्रा', lang: 'भाषा', switch: 'दूसरा व्यक्ति',
    answer: 'उठाइए', decline: 'काटें', calling: 'का कॉल', connecting: 'जुड़ रहा है', listening: 'सुन रहा हूँ', thinking: 'एक पल', speaking: 'बोल रहा हूँ', end: 'कॉल काटें', mute: 'माइक बंद', unmute: 'माइक चालू', type: 'लिखकर बताइए', yes: 'हाँ, ठीक है', saved: 'पक्का हो गया', ended: 'कॉल खत्म', noMic: 'माइक बंद है। लिखकर बताइए।',
    missed: 'इस शिफ्ट के लिए आपको कॉल किया था', callBack: 'मुझे कॉल करें', cantSaid: 'आपने बताया था, नहीं आ पाएँगे', canNow: 'अब आना हो पाएगा', taken: 'कोई और आ रहा है', alerts: 'ऐप बंद हो तब भी कॉल आए', on: 'चालू करें', ios: 'iPhone पर: Share दबाइए, फिर Add to Home Screen, और वहीं से ShiftVoice खोलिए।', blocked: 'सूचनाएँ बंद हैं। फ़ोन की सेटिंग में ShiftVoice के लिए चालू करें।',
  },
  'ta-IN': {
    next: 'அடுத்த ஷிப்ட்', today: 'இன்று', tomorrow: 'நாளை', coming: 'நான் வரேன்', cant: 'வர முடியாது', said: 'நீங்க வர்றது உறுதி', checkin: 'வந்துட்டேன்', working: 'வருகை பதிவாச்சு', none: 'இந்த வாரம் ஷிப்ட் இல்லை', off: 'லீவு',
    hisaab: 'கணக்கு', due: 'இந்த மாதம் இதுவரை', regular: 'சம்பளம்', extra: 'எக்ஸ்ட்ரா ஷிப்ட்', advance: 'அட்வான்ஸ்', days: 'செய்த ஷிப்ட்', talk: 'ShiftVoice கூட பேசுங்க', week: 'இந்த வாரம்', askAdvance: 'அட்வான்ஸ் கேளுங்க', waiting: 'பதிலுக்கு காத்திருக்கு', refused: 'ஒப்புதல் இல்லை', dayoff: 'லீவு கிடைச்சது',
    sure: 'வர முடியாதா', sureNote: 'உங்களுக்கு பதிலா வேற யாரையாவது கூப்பிடுவோம்.', yesCant: 'ஆமா, வர முடியாது', back: 'திரும்ப', amount: 'எவ்வளவு ரூபாய்', send: 'அனுப்பு', sent: 'மேனேஜருக்கு அனுப்பியாச்சு', messages: 'செய்திகள்', noReply: 'இன்னும் பதில் வரல', covering: 'எக்ஸ்ட்ரா', lang: 'மொழி', switch: 'வேற நபர்',
    answer: 'எடுங்க', decline: 'வேண்டாம்', calling: 'கூப்பிடுது', connecting: 'இணைக்கிறது', listening: 'கேக்குறேன்', thinking: 'ஒரு நிமிஷம்', speaking: 'பேசுறேன்', end: 'கால் முடி', mute: 'மைக் ஆஃப்', unmute: 'மைக் ஆன்', type: 'எழுதிச் சொல்லுங்க', yes: 'ஆமா, சரி', saved: 'பதிவாச்சு', ended: 'கால் முடிஞ்சது', noMic: 'மைக் ஆஃப்ல இருக்கு. எழுதிச் சொல்லுங்க.',
    missed: 'இந்த ஷிப்டுக்கு உங்களை கூப்பிட்டோம்', callBack: 'என்னை கூப்பிடுங்க', cantSaid: 'வர முடியாதுன்னு சொன்னீங்க', canNow: 'இப்போ வர முடியும்', taken: 'வேற ஒருத்தர் வராங்க', alerts: 'ஆப் மூடியிருந்தாலும் கால் வரட்டும்', on: 'ஆன் பண்ணு', ios: 'iPhone-ல: Share தட்டுங்க, அப்புறம் Add to Home Screen, அங்கிருந்து ShiftVoice திறங்க.', blocked: 'அறிவிப்புகள் ஆஃப்ல இருக்கு. போன் செட்டிங்ஸ்ல ShiftVoice-க்கு ஆன் பண்ணுங்க.',
  },
  'kn-IN': {
    next: 'ಮುಂದಿನ ಶಿಫ್ಟ್', today: 'ಇಂದು', tomorrow: 'ನಾಳೆ', coming: 'ನಾನು ಬರ್ತೀನಿ', cant: 'ಬರೋಕೆ ಆಗಲ್ಲ', said: 'ನೀವು ಬರೋದು ಖಚಿತ', checkin: 'ಬಂದಿದ್ದೀನಿ', working: 'ಹಾಜರಿ ಆಯ್ತು', none: 'ಈ ವಾರ ಶಿಫ್ಟ್ ಇಲ್ಲ', off: 'ರಜೆ',
    hisaab: 'ಲೆಕ್ಕ', due: 'ಈ ತಿಂಗಳು ಇಲ್ಲಿವರೆಗೆ', regular: 'ಸಂಬಳ', extra: 'ಎಕ್ಸ್‌ಟ್ರಾ ಶಿಫ್ಟ್', advance: 'ಅಡ್ವಾನ್ಸ್', days: 'ಮಾಡಿದ ಶಿಫ್ಟ್', talk: 'ShiftVoice ಜೊತೆ ಮಾತಾಡಿ', week: 'ಈ ವಾರ', askAdvance: 'ಅಡ್ವಾನ್ಸ್ ಕೇಳಿ', waiting: 'ಉತ್ತರ ಬಾಕಿ', refused: 'ಒಪ್ಪಿಲ್ಲ', dayoff: 'ರಜೆ ಸಿಕ್ಕಿದೆ',
    sure: 'ಬರೋಕೆ ಆಗಲ್ವಾ', sureNote: 'ನಿಮ್ಮ ಬದಲು ಬೇರೆಯವರನ್ನು ಕರೀತೀವಿ.', yesCant: 'ಹೌದು, ಬರೋಕೆ ಆಗಲ್ಲ', back: 'ಹಿಂದೆ', amount: 'ಎಷ್ಟು ರೂಪಾಯಿ', send: 'ಕಳಿಸಿ', sent: 'ಮ್ಯಾನೇಜರ್‌ಗೆ ಕಳಿಸಿದೆ', messages: 'ಸಂದೇಶಗಳು', noReply: 'ಇನ್ನೂ ಉತ್ತರ ಬಂದಿಲ್ಲ', covering: 'ಎಕ್ಸ್‌ಟ್ರಾ', lang: 'ಭಾಷೆ', switch: 'ಬೇರೆ ವ್ಯಕ್ತಿ',
    answer: 'ಎತ್ತಿ', decline: 'ಬೇಡ', calling: 'ಕರೀತಿದೆ', connecting: 'ಸಂಪರ್ಕ ಆಗ್ತಿದೆ', listening: 'ಕೇಳ್ತಿದ್ದೀನಿ', thinking: 'ಒಂದು ನಿಮಿಷ', speaking: 'ಮಾತಾಡ್ತಿದ್ದೀನಿ', end: 'ಕಾಲ್ ಮುಗಿಸಿ', mute: 'ಮೈಕ್ ಆಫ್', unmute: 'ಮೈಕ್ ಆನ್', type: 'ಬರೆದು ಹೇಳಿ', yes: 'ಹೌದು, ಸರಿ', saved: 'ಸೇವ್ ಆಯ್ತು', ended: 'ಕಾಲ್ ಮುಗೀತು', noMic: 'ಮೈಕ್ ಆಫ್ ಇದೆ. ಬರೆದು ಹೇಳಿ.',
    missed: 'ಈ ಶಿಫ್ಟ್‌ಗೆ ನಿಮಗೆ ಕಾಲ್ ಮಾಡಿದ್ವಿ', callBack: 'ನನಗೆ ಕಾಲ್ ಮಾಡಿ', cantSaid: 'ಬರೋಕೆ ಆಗಲ್ಲ ಅಂದಿದ್ರಿ', canNow: 'ಈಗ ಬರೋಕೆ ಆಗುತ್ತೆ', taken: 'ಬೇರೆಯವರು ಬರ್ತಿದ್ದಾರೆ', alerts: 'ಆಪ್ ಮುಚ್ಚಿದ್ರೂ ಕಾಲ್ ಬರಲಿ', on: 'ಆನ್ ಮಾಡಿ', ios: 'iPhone ನಲ್ಲಿ: Share ಒತ್ತಿ, ಆಮೇಲೆ Add to Home Screen, ಅಲ್ಲಿಂದ ShiftVoice ತೆರೆಯಿರಿ.', blocked: 'ನೋಟಿಫಿಕೇಶನ್ ಆಫ್ ಆಗಿದೆ. ಫೋನ್ ಸೆಟ್ಟಿಂಗ್ಸ್‌ನಲ್ಲಿ ShiftVoice ಗೆ ಆನ್ ಮಾಡಿ.',
  },
}
const STATION: Partial<Record<Lang, Record<string, string>>> = {
  'hi-IN': { parotta: 'परोटा', biryani: 'बिरयानी', dosa: 'डोसा', meals: 'मील्स', prep: 'तैयारी', counter: 'काउंटर', service: 'सर्विस', cleaning: 'सफ़ाई' },
  'ta-IN': { parotta: 'பரோட்டா', biryani: 'பிரியாணி', dosa: 'தோசை', meals: 'மீல்ஸ்', prep: 'கிச்சன் உதவி', counter: 'கவுண்டர்', service: 'சர்வீஸ்', cleaning: 'சுத்தம்' },
  'kn-IN': { parotta: 'ಪರೋಟ', biryani: 'ಬಿರಿಯಾನಿ', dosa: 'ದೋಸೆ', meals: 'ಮೀಲ್ಸ್', prep: 'ತಯಾರಿ', counter: 'ಕೌಂಟರ್', service: 'ಸರ್ವಿಸ್', cleaning: 'ಸ್ವಚ್ಛತೆ' },
}
export const stationName = (lang: Lang, id: string, name: string) => STATION[lang]?.[id] ?? name
