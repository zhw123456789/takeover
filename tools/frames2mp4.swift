// Encode a folder of numbered PNG frames (000000.png ...) into an H.264 MP4 with AVFoundation.
// Usage: swift tools/frames2mp4.swift <frames-dir> <out.mp4> [fps]
import AVFoundation
import AppKit

let args = CommandLine.arguments
let dir = URL(fileURLWithPath: args[1])
let out = URL(fileURLWithPath: args[2])
let fps = Int32(args.count > 3 ? Int(args[3])! : 24)
let files = try FileManager.default.contentsOfDirectory(atPath: dir.path).filter { $0.hasSuffix(".png") }.sorted()
guard fps > 0, let name = files.first, let first = NSImage(contentsOf: dir.appendingPathComponent(name)),
      let cg0 = first.cgImage(forProposedRect: nil, context: nil, hints: nil) else { fatalError("no frames") }
let w = cg0.width, h = cg0.height
// Keep the previous successful export available even if encoding fails.
let token = UUID().uuidString
let draft = out.deletingLastPathComponent().appendingPathComponent(".draft-\(token).mp4")
let writer = try AVAssetWriter(outputURL: draft, fileType: .mp4)
let input = AVAssetWriterInput(mediaType: .video, outputSettings: [
    AVVideoCodecKey: AVVideoCodecType.h264, AVVideoWidthKey: w, AVVideoHeightKey: h,
    AVVideoCompressionPropertiesKey: [AVVideoAverageBitRateKey: 12_000_000]])
let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: input, sourcePixelBufferAttributes: [
    kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32ARGB, kCVPixelBufferWidthKey as String: w,
    kCVPixelBufferHeightKey as String: h])
writer.add(input)
guard writer.startWriting() else { print("Cannot begin H.264 export"); exit(1) }
writer.startSession(atSourceTime: .zero)
for (i, f) in files.enumerated() {
    autoreleasepool {
        guard let img = NSImage(contentsOf: dir.appendingPathComponent(f)),
              let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else { print("Unreadable frame \(f)"); exit(1) }
        while !input.isReadyForMoreMediaData {
            guard writer.status == .writing else { print("Encoder stopped"); exit(1) }
            usleep(2000)
        }
        var pb: CVPixelBuffer?
        CVPixelBufferPoolCreatePixelBuffer(nil, adaptor.pixelBufferPool!, &pb)
        CVPixelBufferLockBaseAddress(pb!, [])
        let ctx = CGContext(data: CVPixelBufferGetBaseAddress(pb!), width: w, height: h, bitsPerComponent: 8,
                            bytesPerRow: CVPixelBufferGetBytesPerRow(pb!), space: CGColorSpaceCreateDeviceRGB(),
                            bitmapInfo: CGImageAlphaInfo.noneSkipFirst.rawValue)!
        ctx.draw(cg, in: CGRect(x: 0, y: 0, width: w, height: h))
        CVPixelBufferUnlockBaseAddress(pb!, [])
        guard adaptor.append(pb!, withPresentationTime: CMTime(value: CMTimeValue(i), timescale: fps)) else { print("Cannot append \(f)"); exit(1) }
    }
}
input.markAsFinished()
let done = DispatchSemaphore(value: 0)
writer.finishWriting { done.signal() }
done.wait()
guard writer.status == .completed else { print(writer.error?.localizedDescription ?? "Export failed"); exit(1) }
let fm = FileManager.default
if fm.fileExists(atPath: out.path) {
    let backup = out.deletingPathExtension().appendingPathExtension("previous-\(token).mp4")
    try fm.moveItem(at: out, to: backup)
    do { try fm.moveItem(at: draft, to: out) }
    catch { try fm.moveItem(at: backup, to: out); throw error }
    print("Previous export saved to \(backup.path)")
} else {
    try fm.moveItem(at: draft, to: out)
}
print("wrote \(out.path) \(files.count) frames \(w)x\(h) status=\(writer.status.rawValue) \(writer.error?.localizedDescription ?? "")")
