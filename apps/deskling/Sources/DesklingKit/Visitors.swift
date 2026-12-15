import DesklingEvents
import Foundation

/// Characters called on by name for an alert, as `deskling alert --character nook`. Each drops in at the middle of one half of the floor
/// of the screen, beside anyone already waving there, waves until the alert is cleared or you click them, then leaves.
/// The one who lives there carries on as usual, so agents can still talk through them.
@MainActor
public final class Visitors {
    private struct Guest {
        let performer: Performer
        var origin: AgentEvent.Origin?
        var link: URL?
    }

    private let roster: Roster
    private let settings: Settings
    private let floor: Floor
    private let host: Performer
    private let makeWindow: () -> CharacterWindow
    private let alertFrame: () -> CGRect?
    private let openLink: @MainActor (URL, String) -> Void
    private let goTo: @MainActor (AgentEvent.Origin?) -> Bool
    /// Who is visiting, by the project that called them.
    private var guests: [String: Guest] = [:]

    public init(
        roster: Roster, settings: Settings, floor: Floor, host: Performer,
        makeWindow: (() -> CharacterWindow)? = nil,
        alertFrame: @escaping () -> CGRect? = { MainActor.assumeIsolated { Performer.cursorScreenFrame() } },
        openLink: (@MainActor (URL, String) -> Void)? = nil,
        goTo: (@MainActor (AgentEvent.Origin?) -> Bool)? = nil
    ) {
        self.goTo = goTo ?? { AgentApp.goTo($0) }
        self.roster = roster
        self.settings = settings
        self.floor = floor
        self.host = host
        self.makeWindow = makeWindow ?? { CharacterWindow(size: settings.size.size) }
        self.alertFrame = alertFrame
        self.openLink = openLink ?? { url, project in AlertLink.open(url, for: project, settings: settings) }
    }

    /// The projects with someone visiting for them.
    public var visiting: [String] { guests.keys.sorted() }

    /// The visitor for `project`, if any.
    public func performer(for project: String) -> Performer? { guests[project]?.performer }

    /// True if `command` is a visitor's to handle: an alert naming someone other than the host.
    /// Clearing sends any visitor for that project home and is never only theirs.
    public func handle(_ command: DesklingCommand) -> Bool {
        switch command.action {
        case .alert:
            guard let name = command.character, let character = roster.character(named: name),
                  character.id != host.characterID, let text = command.text
            else { return false }
            guard settings.agentsCanSpeak, settings.alertsForAgents, host.isShown else { return true }
            if guests[command.project] != nil {
                if let origin = command.origin { guests[command.project]?.origin = origin }
                if let link = command.open { guests[command.project]?.link = link }
                guests[command.project]?.performer.alert(text)
                return true
            }
            arrive(character, for: command.project, saying: text, origin: command.origin, link: command.open)
            return true
        case .clear:
            dismiss(command.project)
            return false
        case .say:
            return false
        }
    }

    public func dismiss(_ project: String) {
        guard let guest = guests.removeValue(forKey: project) else { return }
        Task { await guest.performer.leave() }
    }

    public func dismissAll() {
        for project in guests.keys { dismiss(project) }
    }

    /// Everyone visiting, with what they are saying and where they stand, to bring back after an update.
    public var resumable: [Resume.Visitor] {
        guests.sorted { $0.key < $1.key }.compactMap { project, guest in
            guard let text = guest.performer.alertText else { return nil }
            return Resume.Visitor(
                project: project, characterID: guest.performer.characterID, text: text,
                origin: guest.origin, link: guest.link, place: guest.performer.place)
        }
    }

    /// Brings back the visitors an update sent away, each to where they stood if that screen is still there.
    public func restore(_ saved: [Resume.Visitor], screens: [CGRect]) {
        guard settings.agentsCanSpeak, settings.alertsForAgents, host.isShown else { return }
        for visitor in saved where guests[visitor.project] == nil {
            guard let character = roster.characters.first(where: { $0.id == visitor.characterID }) else { continue }
            let place = visitor.place.flatMap { screens.contains($0.screen) ? $0 : nil }
            arrive(character, for: visitor.project, saying: visitor.text, origin: visitor.origin, link: visitor.link, at: place)
        }
    }

    /// After a screen change: each visitor finds their place again.
    public func refresh() {
        for guest in guests.values { guest.performer.refresh() }
    }

    /// What a click on a visitor does: opens the page the alert named, else goes to whoever called them.
    /// Either way the click means "seen it", so they head home.
    public func click(_ project: String) {
        guard let guest = guests[project] else { return }
        if let link = guest.link {
            openLink(link, project)
        } else {
            _ = goTo(guest.origin)
        }
        dismiss(project)
    }

    private func arrive(
        _ character: Character, for project: String, saying text: String, origin: AgentEvent.Origin?, link: URL?,
        at place: Place? = nil
    ) {
        let screen = place?.screen ?? alertFrame()
        let performer = Performer(
            character: character, window: makeWindow(), settings: settings,
            visibleFrame: { screen }, alertFrame: alertFrame, floor: floor)
        performer.onAlertClick = { [weak self] in self?.click(project) }
        guests[project] = Guest(performer: performer, origin: origin, link: link)
        performer.visit(saying: text, at: place)
    }
}
