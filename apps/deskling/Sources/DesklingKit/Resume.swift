import DesklingEvents
import Foundation

/// Where a character stands: the usable area of their screen and how far along its floor.
public struct Place: Codable, Equatable, Sendable {
    public let screen: CGRect
    public let offset: CGFloat

    public init(screen: CGRect, offset: CGFloat) {
        self.screen = screen
        self.offset = offset
    }
}

/// Who was on the desktop and what they were telling you, written down just before an update relaunches
/// the app so the new copy can put everyone back.
public struct Resume: Codable, Equatable {
    public struct Visitor: Codable, Equatable {
        public let project: String
        public let characterID: String
        public let text: String
        public var origin: AgentEvent.Origin?
        public var link: URL?
        public var place: Place?
    }

    /// Any older than this was left by an update that never came back up; the alerts in it are stale.
    public static let goodFor: TimeInterval = 600

    public var savedAt = Date()
    /// Where the one who lives on the desktop stood.
    public var host: Place?
    /// The agent sessions they were waving for.
    public var waiting: [WaitingSession] = []
    public var visitors: [Visitor] = []

    public init(host: Place?, waiting: [WaitingSession], visitors: [Visitor], savedAt: Date = Date()) {
        self.savedAt = savedAt
        self.host = host
        self.waiting = waiting
        self.visitors = visitors
    }

    public func save(to settings: Settings) {
        settings.resumeData = try? JSONEncoder().encode(self)
    }

    /// What was saved, once: it is forgotten as it is read, so only the launch right after an update gets it.
    public static func take(from settings: Settings, at now: Date = Date()) -> Resume? {
        guard let data = settings.resumeData else { return nil }
        settings.resumeData = nil
        guard let resume = try? JSONDecoder().decode(Resume.self, from: data),
              now.timeIntervalSince(resume.savedAt) < goodFor
        else { return nil }
        return resume
    }
}
