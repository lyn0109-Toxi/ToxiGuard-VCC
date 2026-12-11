// Local Apple Vision helper. Receives one bounded JSON request on stdin.
import Foundation
import Vision
import ImageIO

struct ProbeImage: Decodable {
    let path: String
    let rotation: Int
}

struct OCRRequest: Decodable {
    let mode: String
    let image: String?
    let probes: [ProbeImage]?
}

struct Word: Encodable {
    let text: String
    let left: Double
    let top: Double
    let width: Double
    let height: Double
    let confidence: Double
}

struct OCRResponse: Encodable {
    let words: [Word]
    let rotation: Int
    let languages: [String]
    let error: String?
}

enum OCRFailure: Error {
    case invalidImage
    case invalidRequest
}

func loadImage(_ path: String) throws -> CGImage {
    let url = URL(fileURLWithPath: path)
    guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
          let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
        throw OCRFailure.invalidImage
    }
    return image
}

func recognize(_ image: CGImage, fast: Bool) throws -> ([VNRecognizedTextObservation], [String]) {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = fast ? .fast : .accurate
    request.usesLanguageCorrection = false
    request.minimumTextHeight = 0.004
    let supported = try request.supportedRecognitionLanguages()
    let requested = ["en-US", "ko-KR"].filter { supported.contains($0) }
    if !requested.isEmpty {
        request.recognitionLanguages = requested
    }
    if #available(macOS 13.0, *) {
        request.automaticallyDetectsLanguage = true
    }
    let handler = VNImageRequestHandler(cgImage: image, orientation: .up, options: [:])
    try handler.perform([request])
    return (Array((request.results ?? []).prefix(12000)), requested)
}

func orientationScore(_ observations: [VNRecognizedTextObservation]) -> Double {
    var score = 0.0
    for observation in observations {
        guard let candidate = observation.topCandidates(1).first else { continue }
        let content = candidate.string.unicodeScalars
        let alphanumericCount = content.filter { CharacterSet.alphanumerics.contains($0) }.count
        let punctuationCount = content.filter {
            !CharacterSet.alphanumerics.contains($0) && !CharacterSet.whitespacesAndNewlines.contains($0)
        }.count
        let confidence = Double(candidate.confidence)
        // Wrong orientations often emit isolated punctuation with high confidence.
        let meaningful = max(0.0, Double(alphanumericCount) - Double(punctuationCount) * 0.35)
        score += meaningful * confidence * confidence
    }
    return score
}

func words(_ observations: [VNRecognizedTextObservation], image: CGImage) -> [Word] {
    let expression = try! NSRegularExpression(pattern: "\\S+")
    let imageWidth = Double(image.width)
    let imageHeight = Double(image.height)
    var result: [Word] = []
    for observation in observations {
        guard let candidate = observation.topCandidates(1).first else { continue }
        let string = candidate.string
        let matches = expression.matches(in: string, range: NSRange(string.startIndex..., in: string))
        for match in matches {
            guard result.count < 30000,
                  let range = Range(match.range, in: string) else { continue }
            let text = String(string[range].prefix(4096))
            let rectangle: CGRect
            if let box = try? candidate.boundingBox(for: range) {
                rectangle = box.boundingBox
            } else if matches.count == 1 {
                rectangle = observation.boundingBox
            } else {
                // Never invent word geometry by distributing a line's characters.
                continue
            }
            let left = max(0.0, min(imageWidth, rectangle.minX * imageWidth))
            let top = max(0.0, min(imageHeight, (1.0 - rectangle.maxY) * imageHeight))
            let width = max(0.0, min(imageWidth - left, rectangle.width * imageWidth))
            let height = max(0.0, min(imageHeight - top, rectangle.height * imageHeight))
            if !text.isEmpty && width > 0 && height > 0 {
                result.append(Word(text: text, left: left, top: top, width: width,
                                   height: height, confidence: Double(candidate.confidence)))
            }
        }
    }
    return result.sorted {
        if $0.top != $1.top { return $0.top < $1.top }
        return $0.left < $1.left
    }
}

func process(_ request: OCRRequest) throws -> OCRResponse {
    if request.mode == "orientation" {
        guard let probes = request.probes, !probes.isEmpty, probes.count <= 4 else {
            throw OCRFailure.invalidRequest
        }
        var bestRotation = 0
        var bestScore = -1.0
        var languages: [String] = []
        for probe in probes {
            guard [0, 90, 180, 270].contains(probe.rotation) else { throw OCRFailure.invalidRequest }
            let image = try loadImage(probe.path)
            let (observations, usedLanguages) = try recognize(image, fast: true)
            let score = orientationScore(observations)
            if score > bestScore {
                bestScore = score
                bestRotation = probe.rotation
                languages = usedLanguages
            }
        }
        return OCRResponse(words: [], rotation: bestRotation, languages: languages, error: nil)
    }
    guard request.mode == "text", let path = request.image else { throw OCRFailure.invalidRequest }
    let image = try loadImage(path)
    let (observations, languages) = try recognize(image, fast: false)
    return OCRResponse(words: words(observations, image: image), rotation: 0,
                       languages: languages, error: nil)
}

do {
    let data = FileHandle.standardInput.readDataToEndOfFile()
    guard data.count <= 65536 else { throw OCRFailure.invalidRequest }
    let request = try JSONDecoder().decode(OCRRequest.self, from: data)
    let response = try process(request)
    FileHandle.standardOutput.write(try JSONEncoder().encode(response))
} catch {
    let failure = error as NSError
    let response = OCRResponse(words: [], rotation: 0, languages: [],
                               error: "Local Vision recognition failed (\(failure.domain):\(failure.code)).")
    if let data = try? JSONEncoder().encode(response) {
        FileHandle.standardOutput.write(data)
    }
    exit(1)
}
