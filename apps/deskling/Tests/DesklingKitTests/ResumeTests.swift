import AppKit
import DesklingEvents
import XCTest
@testable import DesklingKit

/// An update quits the app and starts the new one; everyone on the desktop should come back as they were.
@MainActor
final class ResumeTests: XCTestCase {
    private let screen = CGRect(x: 0, y: 0, width: 1440, height: 900)
    private let away = CGPoint(x: -5000, y: -5000)

    private func settings() -> Settings {
        Settings(defaults: UserDefaults(suiteName: "clawd.tests.\(UUID().uuidString)")!)
    }

    private func roster() -> Roster {
        Roster(clawdDirectory: stagedAnimations(),
               charactersDirectory: stagedAnimations().deletingLastPathComponent().appendingPathComponent("characters"))
    }

    private func eventually(within seconds: Double = 5, _ condition: () -> Bool) async -> Bool {
        let deadline = Date().addingTimeInterval(seconds)
        while Date() < deadline {
            if condition() { return true }
            try? await Task.sleep(for: .milliseconds(20))
        }
        return condition()
    }

    private func scene(_ settings: Settings) -> (host: Performer, window: CharacterWindow, visitors: Visitors, listener: AgentListener) {
        let floor = Floor()
        let window = CharacterWindow(size: CharacterSize.medium.size)
        let host = Performer(
            character: Character.clawd(directory: stagedAnimations()), window: window, settings: settings,
            visibleFrame: { self.screen }, alertFrame: { self.screen },
            cursorLocation: { self.away }, idleTime: { 0 }, floor: floor)
        let visitors = Visitors(
            roster: roster(), settings: settings, floor: floor, host: host, alertFrame: { self.screen },
            openLink: { _, _ in }, goTo: { _ in false })
        let listener = AgentListener(
            performer: host, settings: settings, visitors: visitors,
            openLink: { _, _ in }, goTo: { _ in false }, markWaiting: { _ in })
        return (host, window, visitors, listener)
    }

    func testWhatWasSavedIsReadOnceAndNotWhenStale() {
        let settings = settings()
        let origin = AgentEvent.Origin(processes: [12, 34], bundleID: "com.apple.Terminal", tty: "/dev/ttys003")
        let resume = Resume(
            host: Place(screen: screen, offset: 900),
            waiting: [WaitingSession(id: "claude/abc", agent: "claude", project: "api", since: Date(timeIntervalSince1970: 1000), origin: origin)],
            visitors: [Resume.Visitor(
                project: "littlebear", characterID: "nook", text: "queue is ready", origin: origin,
                link: URL(string: "https://example.com/queue"), place: Place(screen: screen, offset: 300))],
            savedAt: Date(timeIntervalSince1970: 5000))
        resume.save(to: settings)

        XCTAssertEqual(Resume.take(from: settings, at: Date(timeIntervalSince1970: 5030)), resume)
        XCTAssertNil(Resume.take(from: settings, at: Date(timeIntervalSince1970: 5030)), "a later launch starts fresh")

        resume.save(to: settings)
        XCTAssertNil(Resume.take(from: settings, at: Date(timeIntervalSince1970: 5000 + Resume.goodFor + 1)))
    }

    func testHeDropsBackInWhereHeStoodStillWavingForTheSameAgent() async {
        let before = scene(settings())
        defer { before.host.stop() }
        before.host.start()
        before.listener.handle(AgentEvent(agent: "claude", kind: .needsInput, session: "abc", project: "api"))
        let waiting = before.listener.waiting
        XCTAssertEqual(waiting.map(\.project), ["api"])

        let after = scene(settings())
        defer { after.host.stop() }
        // Somewhere he would never choose to wave from, to show he is put back and not sent to the usual spot.
        let place = Place(screen: screen, offset: 1000)
        after.host.start(entrance: true, at: place)
        after.listener.restore(waiting)

        XCTAssertEqual(after.host.place, place)
        XCTAssertEqual(after.listener.waiting, waiting)
        let waving = await eventually { after.window.onClick != nil }
        XCTAssertTrue(waving, "he waves once he has landed")
        XCTAssertEqual(after.host.alertText, "api needs you")
        try? await Task.sleep(for: .seconds(1))
        XCTAssertEqual(after.host.place, place)
    }

    func testAPlaceOnAScreenThatIsGoneIsIgnored() {
        let scene = scene(settings())
        defer { scene.host.stop() }
        scene.host.start(entrance: true, at: Place(screen: CGRect(x: 1440, y: 0, width: 1920, height: 1080), offset: 1000))
        XCTAssertEqual(scene.window.frame.midX, screen.midX, accuracy: 1)
    }

    func testAVisitorComesBackWhereTheyStoodWithWhatTheyWereSaying() async throws {
        let before = scene(settings())
        defer { before.host.stop(); before.visitors.dismissAll() }
        before.host.start()
        let origin = AgentEvent.Origin(processes: [12], bundleID: "com.apple.Terminal")
        before.listener.handle(try XCTUnwrap(DesklingCommand(
            .alert, text: "queue is ready", project: "littlebear", origin: origin, character: "nook",
            open: "https://example.com/queue")))
        let saved = before.visitors.resumable
        XCTAssertEqual(saved.map(\.project), ["littlebear"])
        XCTAssertEqual(saved.first?.text, "queue is ready")
        XCTAssertEqual(saved.first?.origin, origin)
        XCTAssertEqual(saved.first?.link, URL(string: "https://example.com/queue"))
        // Moved along from where a new arrival would stand.
        let place = Place(screen: screen, offset: 1000)
        var moved = try XCTUnwrap(saved.first)
        moved.place = place

        let after = scene(settings())
        defer { after.host.stop(); after.visitors.dismissAll() }
        after.host.start()
        after.visitors.restore([moved], screens: [screen])

        let visitor = try XCTUnwrap(after.visitors.performer(for: "littlebear"))
        XCTAssertEqual(visitor.characterID, saved.first?.characterID)
        XCTAssertEqual(visitor.alertText, "queue is ready")
        XCTAssertEqual(visitor.place, place)
        try? await Task.sleep(for: .seconds(3))
        XCTAssertEqual(visitor.place, place, "they wave from where they stood, not the usual spot")
        XCTAssertEqual(after.visitors.resumable, [moved], "and would survive the next update too")
    }
}
