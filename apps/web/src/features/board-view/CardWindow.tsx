// The window with all the details of one card (FR-CRD-03). It is read only for now.
// It has its own address, /boards/:boardId/cards/:cardId, and the address alone decides if it
// is open. So a card can be shared as a link, and it stays open after a reload.
import type { ReactNode } from 'react'
import {
  useLocation,
  useNavigate,
  useOutletContext,
  useParams,
} from 'react-router'

import { UserAvatar } from '@/components/UserAvatar'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'

import type { BoardCard, BoardList } from './board-view-api'
import { cardLinkId, type CardLinkState } from './card-link'
import { DueDate, type DateSettings } from './DueDate'

// The board page already has every card, so it hands them over and nothing is loaded again.
export type CardWindowContext = {
  lists: BoardList[]
  cards: BoardCard[]
  dateSettings: DateSettings
}

// Big, like a page of its own. Never taller than the screen: then the inside scrolls.
// w-[calc(100%-2rem)] keeps a margin at the sides on a tablet.
// p-0 and gap-0: the parts inside go up to the edges and have their own space.
const CARD_WINDOW_SIZE =
  'flex max-h-[85vh] min-h-[min(32rem,85vh)] w-[calc(100%-2rem)] flex-col gap-0 overflow-hidden p-0 sm:max-w-4xl'

export function CardWindow() {
  // The route is /boards/:boardId/cards/:cardId, so both are always there.
  const { boardId = '', cardId = '' } = useParams()
  const { lists, cards, dateSettings } = useOutletContext<CardWindowContext>()
  const navigate = useNavigate()
  const state = useLocation().state as CardLinkState | null

  const card = cards.find((item) => item.id === cardId)

  const close = () => {
    // Opened from the board: go back to it, so no extra step is left in the history.
    if (state?.fromBoard) void navigate(-1)
    // Opened from a shared link: there is no board to go back to, so open it here.
    else void navigate(`/boards/${boardId}`, { replace: true })
  }

  return (
    <Dialog open onOpenChange={close}>
      <DialogContent
        className={card && CARD_WINDOW_SIZE}
        onCloseAutoFocus={(event) => {
          event.preventDefault()
          document.getElementById(cardLinkId(cardId))?.focus()
        }}
      >
        {card ? (
          <CardDetails
            card={card}
            listTitle={lists.find((list) => list.id === card.list_id)?.title}
            dateSettings={dateSettings}
          />
        ) : (
          <DialogHeader>
            <DialogTitle>Card not found</DialogTitle>
            <DialogDescription>
              It may have been deleted, or the link is wrong.
            </DialogDescription>
          </DialogHeader>
        )}
      </DialogContent>
    </Dialog>
  )
}

// A bar with the list on top. Under it, the title and description on the left, and the short
// details on the right.
function CardDetails({
  card,
  listTitle,
  dateSettings,
}: {
  card: BoardCard
  listTitle: string | undefined
  dateSettings: DateSettings
}) {
  return (
    <>
      {/* pr-16 leaves room for the close button. */}
      <div className="shrink-0 border-b py-5 pr-16 pl-6">
        <DialogDescription className="truncate">
          In list:{' '}
          <span className="font-medium text-foreground">{listTitle}</span>
        </DialogDescription>
      </div>
      {/* On a narrow screen the two parts are under each other and scroll together. */}
      <div className="min-h-0 grow overflow-y-auto md:flex md:overflow-hidden">
        <div className="space-y-6 p-6 md:min-w-0 md:grow md:overflow-y-auto">
          <DialogTitle className="text-2xl leading-snug font-bold wrap-anywhere">
            {card.title}
          </DialogTitle>
          <Detail title="Description">
            {card.description ? (
              // The description is plain text: keep the line breaks the user typed.
              <p className="leading-relaxed wrap-anywhere whitespace-pre-wrap">
                {card.description}
              </p>
            ) : (
              <Empty>No description</Empty>
            )}
          </Detail>
        </div>
        <div className="space-y-6 border-t bg-muted p-6 md:w-72 md:shrink-0 md:overflow-y-auto md:border-t-0 md:border-l">
          <Detail title="Due date">
            {card.due_date ? (
              <DueDate dueDate={card.due_date} dateSettings={dateSettings} />
            ) : (
              <Empty>No due date</Empty>
            )}
          </Detail>
          <Detail title="Assigned to">
            {card.assignees.length > 0 ? (
              <ul className="space-y-2">
                {card.assignees.map((user) => (
                  <li key={user.id} className="flex items-center gap-2">
                    {/* The name is written next to it, so screen readers skip the circle. */}
                    <span aria-hidden>
                      <UserAvatar name={user.display_name} size="sm" />
                    </span>
                    <span className="min-w-0 wrap-anywhere">
                      {user.display_name}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <Empty>Nobody</Empty>
            )}
          </Detail>
        </div>
      </div>
    </>
  )
}

function Detail({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-1.5">
      <h3 className="font-semibold">{title}</h3>
      {children}
    </section>
  )
}

function Empty({ children }: { children: ReactNode }) {
  return <p className="text-muted-foreground">{children}</p>
}
