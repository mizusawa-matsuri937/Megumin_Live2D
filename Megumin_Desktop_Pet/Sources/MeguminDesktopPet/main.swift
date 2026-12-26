import AppKit

// A pipe-only operation, independent of the running pet and screen permissions.
if CommandLine.arguments.contains("--crop-portraits") {
    PortraitCrop.run()
    exit(0)
}

// LaunchServices must run this inside the signed .app, not as a shell helper.
// No gateway, pet instance lock, network, OCR, audio, or persisted pixels.
let screenCheck = CommandLine.arguments.contains("--check-screen-access")
let requestAccess = CommandLine.arguments.contains("--request-screen-access")
if screenCheck || requestAccess {
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    Task { @MainActor in
        let provider = SystemScreenCaptureProvider(observeWorkspaceActivation: false)
        if requestAccess && !provider.hasPermission() {
            _ = provider.requestPermissionOnce()
        }
        guard provider.hasPermission() else {
            print("SCREEN_CHECK permission_required")
            exit(2)
        }
        do {
            let frame = try await provider.captureSingleFrame(maxLongEdge: 128)
            let levels = FrameDiffAnalyzer.lumaGrid(from: frame)
            let varied = levels.min() != levels.max()
            print("SCREEN_CHECK captured width=\(frame.width) height=\(frame.height) varied=\(varied)")
            exit(0)
        } catch {
            print(ScreenCaptureError.isPermissionError(error)
                ? "SCREEN_CHECK permission_denied" : "SCREEN_CHECK capture_failed")
            exit(3)
        }
    }
    app.run()
} else {
    PetAppEntry.run()
}
