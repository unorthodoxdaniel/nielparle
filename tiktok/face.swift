// Finds where he is in a clip without the laptop in shot: samples frames between two times, runs
// Apple's face detection and prints one JSON line per frame with the biggest face's box, as fractions
// of the upright frame (0,0 = top left): {"t": s, "face": [left, top, right, bottom]} (face is null
// when none is found). The box covers roughly eyebrows to chin; the caller adds room for the hat and
// beard. Usage: face <video> <from> <to> [step, default 1]
import AVFoundation
import Vision
import Foundation

let args = CommandLine.arguments
guard args.count >= 4 else { fputs("usage: face <video> <from> <to> [step]\n", stderr); exit(1) }
let asset = AVURLAsset(url: URL(fileURLWithPath: args[1]))
let duration = CMTimeGetSeconds(asset.duration)
let step = args.count > 4 ? Double(args[4])! : 1.0
let gen = AVAssetImageGenerator(asset: asset)
gen.appliesPreferredTrackTransform = true
gen.requestedTimeToleranceBefore = CMTime(value: 1, timescale: 30)
gen.requestedTimeToleranceAfter = CMTime(value: 1, timescale: 30)
gen.maximumSize = CGSize(width: 720, height: 720)

var t = Double(args[2])!
let until = min(Double(args[3])!, duration)
while t < until {
  autoreleasepool {
    var face: Any = NSNull()
    if let img = try? gen.copyCGImage(at: CMTime(seconds: t, preferredTimescale: 600), actualTime: nil) {
      let req = VNDetectFaceRectanglesRequest()
      try? VNImageRequestHandler(cgImage: img).perform([req])
      if let best = (req.results ?? []).max(by: { $0.boundingBox.width < $1.boundingBox.width }) {
        let b = best.boundingBox  // normalised, origin bottom left
        let r = { (v: CGFloat) -> Double in (Double(v) * 1000).rounded() / 1000 }
        face = [r(b.minX), r(1 - b.maxY), r(b.maxX), r(1 - b.minY)]
      }
    }
    let obj: [String: Any] = ["t": (t * 100).rounded() / 100, "face": face]
    let data = try! JSONSerialization.data(withJSONObject: obj)
    print(String(data: data, encoding: .utf8)!)
    fflush(stdout)
  }
  t += step
}
