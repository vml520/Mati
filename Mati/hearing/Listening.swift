import Foundation
import Speech

let args = CommandLine.arguments
guard args.count >= 3 else {
    FileHandle.standardError.write("usage: Listening <in.wav> <out.json> [locale]\n".data(using: .utf8)!)
    exit(2)
}
let input = URL(fileURLWithPath: args[1])
let output = URL(fileURLWithPath: args[2])
let localeId = args.count > 3 ? args[3] : "en-US"

var task: SFSpeechRecognitionTask?

func finish(_ obj: [String: String]) -> Never {
    if let data = try? JSONSerialization.data(withJSONObject: obj) {
        try? data.write(to: output, options: .atomic)
    }
    exit(0)
}

func recognize() {
    guard let r = SFSpeechRecognizer(locale: Locale(identifier: localeId)) else {
        finish(["error": "This Mac has no recognizer for \(localeId).", "code": "locale"])
    }
    guard r.supportsOnDeviceRecognition else {
        finish(["error": "This Mac cannot recognise \(localeId) on its own.", "code": "locale"])
    }
    let req = SFSpeechURLRecognitionRequest(url: input)
    req.requiresOnDeviceRecognition = true
    req.shouldReportPartialResults = false
    if #available(macOS 13, *) { req.addsPunctuation = true }
    task = r.recognitionTask(with: req) { result, error in
        if let result = result, result.isFinal {
            finish(["text": result.bestTranscription.formattedString])
        }
        if let error = error as NSError? {
            if error.code == 1110 { finish(["text": ""]) }
            finish(["error": error.localizedDescription, "code": "recognizer"])
        }
    }
}

switch SFSpeechRecognizer.authorizationStatus() {
case .authorized:
    recognize()
case .notDetermined:
    SFSpeechRecognizer.requestAuthorization { status in
        if status == .authorized {
            DispatchQueue.main.async { recognize() }
        } else {
            finish(["error": "Speech Recognition is not allowed.", "code": "denied"])
        }
    }
default:
    finish(["error": "Speech Recognition is not allowed.", "code": "denied"])
}

DispatchQueue.main.asyncAfter(deadline: .now() + 120) {
    finish(["error": "No answer from the recognizer.", "code": "timeout"])
}
dispatchMain()
