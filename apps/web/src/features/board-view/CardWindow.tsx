// The window with all the details of one card (FR-CRD-03), where they can be edited
// (FR-CRD-04 to FR-CRD-06), and the card moved (FR-RT-10) or deleted (FR-CRD-07).
// It has its own address, /boards/:boardId/cards/:cardId, and the address alone decides if it
// is open. So a card can be shared as a link, and it stays open after a reload.
import {
  ClockIcon,
  ListIcon,
  PencilIcon,
  TextAlignStartIcon,
  UsersIcon,
  type LucideIcon,
} from 'lucide-react'
import { useState, type ReactNode } from 'react'
import {
  useLocation,
  useNavigate,
  useOutletContext,
  useParams,
} from 'react-router'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Comments } from '@/features/comments/Comments'
import { hasUnsavedComment } from '@/features/comments/unsaved-comment'
import { isInToast } from '@/lib/notify'

import { Assignees } from './Assignees'
import type {
  BoardCard,
  BoardList,
  Member,
  PermissionKey,
} from './board-view-api'
import { cardLinkId, type CardLinkState } from './card-link'
import { CardMenu } from './CardMenu'
import { DueDate, type DateSettings } from './DueDate'
import { EditCardForm } from './EditCardForm'
import { EditDueDateForm } from './EditDueDateForm'
import type { CardMove } from './move-card'
import { MoveCardForm } from './MoveCardForm'

// The board page already has every card, so it hands them over and nothing is loaded again.
export type CardWindowContext = {
  lists: BoardList[]
  cards: BoardCard[]
  members: Member[]
  dateSettings: DateSettings
  // These only decide which buttons are shown. The API checks every request again.
  canEdit: boolean
  canDelete: boolean
  onMoveCard: (move: CardMove) => void
  // True while a move of this card is not saved yet.
  isMoving: (cardId: string) => boolean
  // The same, for the comments.
  can: (key: PermissionKey) => boolean
}

type EditablePart = 'text' | 'dueDate' | 'place'

// p-0 and gap-0: the parts inside go up to the edges and have their own space.
const CARD_WINDOW_LAYOUT = 'gap-0 overflow-hidden p-0'

export function CardWindow() {
  // The route is /boards/:boardId/cards/:cardId, so both are always there.
  const { boardId = '', cardId = '' } = useParams()
  const board = useOutletContext<CardWindowContext>()
  const navigate = useNavigate()
  const state = useLocation().state as CardLinkState | null

  // Only one part is edited at a time. Saving one changes the card's version, so a second open
  // edit would look as if someone else had changed the card.
  const [editing, setEditing] = useState<EditablePart | null>(null)

  const card = board.cards.find((item) => item.id === cardId)

  const close = () => {
    // Opened from the board: go back to it, so no extra step is left in the history.
    if (state?.fromBoard) void navigate(-1)
    // Opened from a shared link: there is no board to go back to, so open it here.
    else void navigate(`/boards/${boardId}`, { replace: true })
  }

  return (
    <Dialog open onOpenChange={close}>
      <DialogContent
        size={card ? 'large' : 'small'}
        className={card && CARD_WINDOW_LAYOUT}
        // While editing, Escape cancels the edit and a click outside does nothing, so typed
        // text is not lost by accident. The same for a comment that is not sent yet.
        onEscapeKeyDown={(event) => {
          if (!editing && !hasUnsavedComment()) return
          event.preventDefault()
          setEditing(null)
        }}
        // Closing a toast is also a click outside, and must not close the window.
        onInteractOutside={(event) => {
          if (editing || hasUnsavedComment() || isInToast(event.target))
            event.preventDefault()
        }}
        onCloseAutoFocus={(event) => {
          event.preventDefault()
          document.getElementById(cardLinkId(cardId))?.focus()
        }}
      >
        {card ? (
          <CardDetails
            card={card}
            board={board}
            editing={editing}
            onEdit={setEditing}
            onDeleted={close}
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
  board,
  editing,
  onEdit,
  onDeleted,
}: {
  card: BoardCard
  board: CardWindowContext
  editing: EditablePart | null
  onEdit: (part: EditablePart | null) => void
  onDeleted: () => void
}) {
  const { lists, cards, members, dateSettings, canEdit, canDelete } = board
  const listTitle = lists.find((list) => list.id === card.list_id)?.title

  // The part that was edited last. When its form closes, the keyboard focus goes back to its
  // button.
  const [lastEdited, setLastEdited] = useState<EditablePart | null>(null)
  const startEditing = (part: EditablePart) => {
    onEdit(part)
    setLastEdited(part)
  }
  const stopEditing = () => onEdit(null)
  // Not while a move is being saved: it gives the card a new version, and an edit that started
  // before that would look as if someone else had changed the card.
  const showEditButtons =
    canEdit && editing === null && !board.isMoving(card.id)

  return (
    <>
      {/* pr-14 leaves room for the close button. */}
      <div className="flex h-16 shrink-0 items-center justify-between gap-2 border-b pr-14 pl-6">
        <DialogDescription className="truncate">
          In list:{' '}
          <span className="font-medium text-foreground">{listTitle}</span>
        </DialogDescription>
        {canDelete && editing === null && (
          <CardMenu card={card} onDeleted={onDeleted} />
        )}
      </div>
      {/* On a narrow screen everything is in one column that scrolls together, and the comments
          come last ("order-last"), so a long thread does not push the due date far down.
          "contents" means: as if this div were not there, so its two parts join the column. */}
      <div className="flex min-h-0 grow flex-col overflow-y-auto md:flex-row md:overflow-hidden">
        <div className="contents md:block md:min-w-0 md:grow md:overflow-y-auto">
          <div className="space-y-6 p-6">
            {editing === 'text' ? (
              <EditCardForm card={card} onClose={stopEditing} />
            ) : (
              <>
                <div className="flex items-start justify-between gap-4">
                  <DialogTitle className="min-w-0 text-2xl leading-snug font-bold wrap-anywhere">
                    {card.title}
                  </DialogTitle>
                  {showEditButtons && (
                    <Button
                      variant="outline"
                      size="sm"
                      aria-label="Edit title and description"
                      autoFocus={lastEdited === 'text'}
                      onClick={() => startEditing('text')}
                    >
                      <PencilIcon aria-hidden />
                      Edit
                    </Button>
                  )}
                </div>
                <Detail title="Description" icon={TextAlignStartIcon}>
                  {card.description ? (
                    // The description is plain text: keep the line breaks the user typed.
                    <p className="leading-relaxed wrap-anywhere whitespace-pre-wrap">
                      {card.description}
                    </p>
                  ) : (
                    <Empty>No description</Empty>
                  )}
                </Detail>
              </>
            )}
          </div>
          <div className="order-last border-t p-6">
            <Comments
              // Another card is another thread: start with an empty box.
              key={card.id}
              card={card}
              dateSettings={dateSettings}
              can={board.can}
            />
          </div>
        </div>
        <div className="space-y-6 border-t bg-muted p-6 md:w-72 md:shrink-0 md:overflow-y-auto md:border-t-0 md:border-l">
          <Detail title="List" icon={ListIcon}>
            {editing === 'place' ? (
              <MoveCardForm
                card={card}
                lists={lists}
                cards={cards}
                onMove={board.onMoveCard}
                onClose={stopEditing}
              />
            ) : (
              <>
                <p className="wrap-anywhere">{listTitle}</p>
                {showEditButtons && (
                  <Button
                    variant="outline"
                    size="sm"
                    className="mt-1 flex"
                    autoFocus={lastEdited === 'place'}
                    onClick={() => startEditing('place')}
                  >
                    Move
                  </Button>
                )}
              </>
            )}
          </Detail>
          <Detail title="Due date" icon={ClockIcon}>
            {editing === 'dueDate' ? (
              <EditDueDateForm
                card={card}
                dateSettings={dateSettings}
                onClose={stopEditing}
              />
            ) : (
              <>
                {card.due_date ? (
                  <DueDate
                    dueDate={card.due_date}
                    dateSettings={dateSettings}
                  />
                ) : (
                  <Empty>No due date</Empty>
                )}
                {showEditButtons && (
                  <Button
                    variant="outline"
                    size="sm"
                    className="mt-1 flex"
                    autoFocus={lastEdited === 'dueDate'}
                    onClick={() => startEditing('dueDate')}
                  >
                    {card.due_date ? 'Change due date' : 'Set due date'}
                  </Button>
                )}
              </>
            )}
          </Detail>
          <Detail title="Assigned to" icon={UsersIcon}>
            <Assignees
              card={card}
              members={members}
              canChange={showEditButtons}
            />
          </Detail>
        </div>
      </div>
    </>
  )
}

function Detail({
  title,
  icon: Icon,
  children,
}: {
  title: string
  icon: LucideIcon
  children: ReactNode
}) {
  return (
    <section className="space-y-2">
      {/* Bigger than the text under it, so the parts of the window are easy to find. */}
      <h3 className="flex items-center gap-2 text-base font-bold">
        <Icon aria-hidden className="size-4 shrink-0 text-muted-foreground" />
        {title}
      </h3>
      {children}
    </section>
  )
}

function Empty({ children }: { children: ReactNode }) {
  return <p className="text-muted-foreground">{children}</p>
}
