import type { Lang } from './types'

/** Everything the cook reads, in the cook's language. */
const EN = {
  ask: 'What finished?', hint: 'Hold the button and say it.', hold: 'Hold to talk', listen: 'Listening', think: 'One moment', undo: 'Undo', now: 'Finished now', low: 'plates left', back: 'It’s back',
  list: 'Choose from the menu', type: 'Type instead', staff: 'Waiters and bookings', online: 'Online menu', said: 'You said', yes: 'Yes, finished', no: 'No, we have it', asks: 'is asking', stopped: 'Stopped', until: 'Back around', plates: 'Plates left', save: 'Save count', finish: 'Mark as finished', off: 'Finished', on: 'Available now', send: 'Send', cancel: 'Close',
}
export const WORDS: Record<Lang, typeof EN> = {
  'en-IN': EN,
  'hi-IN': { ask: 'क्या खत्म हुआ?', hint: 'बटन दबाकर बोलिए।', hold: 'दबाकर बोलिए', listen: 'सुन रहा हूँ', think: 'एक मिनट', undo: 'वापस लो', now: 'अभी खत्म', low: 'प्लेट बची', back: 'आ गया', list: 'मेन्यू से चुनिए', type: 'लिखकर बताइए', staff: 'वेटर और बुकिंग', online: 'ऑनलाइन मेन्यू', said: 'आपने कहा', yes: 'हाँ, खत्म', no: 'नहीं, है', asks: 'पूछ रहे हैं', stopped: 'बंद किया', until: 'वापस करीब', plates: 'कितनी प्लेट बची', save: 'गिनती सेव करो', finish: 'खत्म हो गया', off: 'खत्म', on: 'अभी है', send: 'भेजो', cancel: 'बंद करो' },
  'ta-IN': { ask: 'எது தீந்துச்சு?', hint: 'பட்டனை அழுத்திப் பேசுங்க.', hold: 'அழுத்திப் பேசுங்க', listen: 'கேக்குறேன்', think: 'ஒரு நிமிஷம்', undo: 'மாத்து', now: 'இப்போ இல்ல', low: 'பிளேட் இருக்கு', back: 'வந்தாச்சு', list: 'மெனுவில் எடுங்க', type: 'எழுதிச் சொல்லுங்க', staff: 'வெயிட்டர், புக்கிங்', online: 'ஆன்லைன் மெனு', said: 'நீங்க சொன்னது', yes: 'ஆமா, தீந்துச்சு', no: 'இல்ல, இருக்கு', asks: 'கேக்குறாங்க', stopped: 'நிறுத்தியாச்சு', until: 'திரும்ப சுமார்', plates: 'எத்தனை பிளேட் இருக்கு', save: 'எண்ணிக்கை சேமி', finish: 'தீந்து போச்சு', off: 'இல்ல', on: 'இப்போ இருக்கு', send: 'அனுப்பு', cancel: 'மூடு' },
  'kn-IN': { ask: 'ಏನು ಖಾಲಿ ಆಯ್ತು?', hint: 'ಬಟನ್ ಒತ್ತಿ ಹಿಡಿದು ಹೇಳಿ.', hold: 'ಒತ್ತಿ ಹಿಡಿದು ಹೇಳಿ', listen: 'ಕೇಳ್ತಿದ್ದೇನೆ', think: 'ಒಂದು ನಿಮಿಷ', undo: 'ವಾಪಸ್', now: 'ಈಗ ಖಾಲಿ', low: 'ಪ್ಲೇಟ್ ಇದೆ', back: 'ಬಂತು', list: 'ಮೆನುವಿನಿಂದ ಆರಿಸಿ', type: 'ಬರೆದು ಹೇಳಿ', staff: 'ವೇಟರ್, ಬುಕಿಂಗ್', online: 'ಆನ್‌ಲೈನ್ ಮೆನು', said: 'ನೀವು ಹೇಳಿದ್ದು', yes: 'ಹೌದು, ಖಾಲಿ', no: 'ಇಲ್ಲ, ಇದೆ', asks: 'ಕೇಳ್ತಿದ್ದಾರೆ', stopped: 'ನಿಲ್ಲಿಸಿದೆ', until: 'ಮತ್ತೆ ಸುಮಾರು', plates: 'ಎಷ್ಟು ಪ್ಲೇಟ್ ಇದೆ', save: 'ಲೆಕ್ಕ ಸೇವ್ ಮಾಡಿ', finish: 'ಖಾಲಿ ಆಯ್ತು', off: 'ಖಾಲಿ', on: 'ಈಗ ಇದೆ', send: 'ಕಳಿಸಿ', cancel: 'ಮುಚ್ಚಿ' },
}
export const SAYINGS: Record<Lang, string[]> = {
  'en-IN': ['Mutton is finished', '2 paneer tikka left', 'Tandoor is down for half an hour'],
  'hi-IN': ['Mutton khatam', 'Paneer do plate bacha hai', 'Tandoor band hai, aadha ghanta'],
  'ta-IN': ['மட்டன் தீந்து போச்சு', 'பன்னீர் ரெண்டு பிளேட் இருக்கு', 'மட்டன் வந்தாச்சு'],
  'kn-IN': ['ಮಟನ್ ಖಾಲಿ ಆಯ್ತು', 'ಪನೀರ್ ಎರಡು ಪ್ಲೇಟ್ ಇದೆ', 'ಮಟನ್ ಬಂತು'],
}

/** The cook's language on the cook's phone. Everyone else reads English. */
export const wordsFor = (role: string, lang: Lang) => WORDS[role === 'cook' ? lang : 'en-IN']
