// Print the size, frame count and duration of an MP4 read back with AVFoundation (no ffprobe on this machine).
// Usage: swift tools/mp4info.swift <file.mp4>   -> JSON {"w","h","frames","seconds","fps"}
import AVFoundation

let url = URL(fileURLWithPath: CommandLine.arguments[1])
let asset = AVURLAsset(url: url)
guard let track = asset.tracks(withMediaType: .video).first else { fatalError("no video track") }
let size = track.naturalSize
let reader = try AVAssetReader(asset: asset)
let out = AVAssetReaderTrackOutput(track: track, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA])
reader.add(out)
reader.startReading()
var n = 0
while let sb = out.copyNextSampleBuffer() { if CMSampleBufferGetImageBuffer(sb) != nil { n += 1 } }  // decoded pictures only
let secs = CMTimeGetSeconds(asset.duration)
print("{\"w\": \(Int(size.width)), \"h\": \(Int(size.height)), \"frames\": \(n), \"seconds\": \(String(format: "%.3f", secs)), \"fps\": \(String(format: "%.3f", track.nominalFrameRate))}")
