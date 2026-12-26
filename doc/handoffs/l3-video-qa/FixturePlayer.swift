import AppKit
import AVFoundation
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let window = NSWindow(contentRect: .init(x:-5000,y:-5000,width:160,height:90), styleMask:.borderless, backing:.buffered, defer:false)
window.title = "L3Fixture"
window.alphaValue = 0.01
window.orderBack(nil)
let movie = URL(fileURLWithPath: CommandLine.arguments[1])
let moviePlayer = AVPlayer(url:movie)
let layer = AVPlayerLayer(player:moviePlayer)
window.contentView!.wantsLayer=true
window.contentView!.layer=layer
DispatchQueue.global().async {
    if FileHandle.standardInput.readData(ofLength:1) == Data([1]) {
        DispatchQueue.main.async { moviePlayer.play() }
    }
}
DispatchQueue.main.asyncAfter(deadline:.now()+19){ app.terminate(nil) }
app.run()
