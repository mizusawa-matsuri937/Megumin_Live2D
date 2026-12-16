// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "MeguminDesktopPet",
    defaultLocalization: "zh-Hans",
    platforms: [
        .macOS(.v14),
    ],
    products: [
        .executable(
            name: "MeguminDesktopPet",
            targets: ["MeguminDesktopPet"]
        ),
    ],
    dependencies: [],
    targets: [
        .executableTarget(
            name: "MeguminDesktopPet",
            dependencies: [],
            path: "Sources/MeguminDesktopPet",
            exclude: []
        ),
        .testTarget(
            name: "MeguminDesktopPetTests",
            dependencies: ["MeguminDesktopPet"],
            path: "Tests/MeguminDesktopPetTests"
        ),
    ]
)
