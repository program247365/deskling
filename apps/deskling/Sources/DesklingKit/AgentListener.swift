import DesklingEvents
import Foundation

/// Hears what coding agents are doing (posted by `deskling-hook`) and has the character react.
@MainActor
public final class AgentListener {
    private let performer: Performer
    private let settings: Settings
    private let visitors: Visitors?
    private let openLink: @MainActor (URL, String) -> Void
    private let goTo: @MainActor (AgentEvent.Origin?) -> Bool
    private let markWaiting: @MainActor (AgentEvent.Origin?) -> Void
    private var desk = AgentDesk()
    private var observer: NSObjectProtocol?
    private var commandObserver: NSObjectProtocol?

    public init(
        performer: Performer, settings: Settings, visitors: Visitors? = nil,
        openLink: (@MainActor (URL, String) -> Void)? = nil,
        goTo: (@MainActor (AgentEvent.Origin?) -> Bool)? = nil,
        markWaiting: (@MainActor (AgentEvent.Origin?) -> Void)? = nil
    ) {
        self.goTo = goTo ?? { AgentApp.goTo($0) }
        self.markWaiting = markWaiting ?? { RexApp.markWaiting($0?.rexBlock) }
        self.performer = performer
        self.settings = settings
        self.visitors = visitors
        self.openLink = openLink ?? { url, project in AlertLink.open(url, for: project, settings: settings) }
        performer.onAlertClick = { [weak self] in self?.goToWaiting() }
        observer = DistributedNotificationCenter.default().addObserver(
            forName: AgentEvent.notificationName, object: nil, queue: .main
        ) { [weak self] notification in
            guard let event = AgentEvent(userInfo: notification.userInfo) else { return }
            MainActor.assumeIsolated { self?.handle(event) }
        }
        commandObserver = DistributedNotificationCenter.default().addObserver(
            forName: DesklingCommand.notificationName, object: nil, queue: .main
        ) { [weak self] notification in
            guard let command = DesklingCommand(userInfo: notification.userInfo) else { return }
            MainActor.assumeIsolated { self?.handle(command) }
        }
    }

    /// Something an agent asked him to say, act out, or come and tell you.
    public func handle(_ command: DesklingCommand, at now: Date = Date()) {
        if visitors?.handle(command) == true {
            if command.action == .alert, settings.agentsCanSpeak, settings.alertsForAgents { markWaiting(command.origin) }
            return
        }
        let reactions = desk.handle(command, at: now, speaks: settings.agentsCanSpeak, alerts: settings.alertsForAgents)
        if command.action == .alert, !reactions.isEmpty { markWaiting(command.origin) }
        apply(reactions)
    }

    /// The sessions waiting on you, longest-waiting first, for the menu.
    public var waiting: [WaitingSession] { desk.waiting }

    /// Goes back to waving for the sessions that were waiting before an update relaunched the app.
    public func restore(_ sessions: [WaitingSession]) {
        guard settings.alertsForAgents else { return }
        apply(desk.restore(sessions).map { [$0] } ?? [])
    }

    public func handle(_ event: AgentEvent, at now: Date = Date()) {
        let reactions = desk.handle(event, at: now, ambient: settings.reactsToAgents, alerts: settings.alertsForAgents)
        // The tab says so too, where the terminal has a way to show it.
        if event.kind == .needsInput, !reactions.isEmpty { markWaiting(event.origin) }
        apply(reactions)
    }

    private func apply(_ reactions: [AgentReaction]) {
        for reaction in reactions {
            switch reaction {
            // A character with no act for the role still says the words.
            case let .perform(role, saying?) where !performer.hasActs(for: role): performer.speak(saying)
            case let .perform(role, saying): performer.react(role, saying: saying)
            case let .speak(text): performer.speak(text)
            case let .alert(text): performer.alert(text)
            case .clearAlert: performer.clearAlert()
            }
        }
    }

    /// Takes you to the agent that has waited longest: the page its alert named, else its very tab where the terminal allows.
    /// Either way the click means "seen it", so he stops waving for that one.
    public func goToWaiting() {
        guard let session = desk.waiting.first else { return }
        if let link = session.link {
            openLink(link, session.project)
        } else {
            _ = goTo(session.origin)
        }
        apply(desk.wentTo(session.id).map { [$0] } ?? [])
    }

    public func dismissAll() {
        visitors?.dismissAll()
        desk.dismissAll()
        performer.clearAlert()
    }

    /// Stops waving for one session; the others keep their place.
    public func dismiss(_ id: String) {
        switch desk.dismiss(id) {
        case let .alert(text): performer.alert(text)
        case .clearAlert: performer.clearAlert()
        default: break
        }
    }
}
