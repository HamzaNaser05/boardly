// A temporary page that shows every UI part, so we can check the look in light and dark.
// It is removed when the real pages arrive (PR 11).
import { useState } from 'react'

import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { useTheme } from '@/hooks/useTheme'
import type { Theme } from '@/lib/theme'

const THEMES: { value: Theme; label: string }[] = [
  { value: 'light', label: 'Light' },
  { value: 'dark', label: 'Dark' },
  { value: 'system', label: 'Same as my device' },
]

const ROLES = ['Owner', 'Admin', 'Editor', 'Viewer']

export function UiDemoPage() {
  const [theme, setTheme] = useState<Theme>('system')
  useTheme(theme)

  return (
    <main className="mx-auto max-w-3xl space-y-6 px-6 py-10">
      <header className="space-y-2">
        <h1 className="text-3xl font-bold tracking-tight">Boardly UI kit</h1>
        <p className="text-muted-foreground">
          A temporary page to check the look: font, colors and components.
        </p>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Theme">
          {THEMES.map((option) => (
            <Button
              key={option.value}
              variant={theme === option.value ? 'default' : 'outline'}
              aria-pressed={theme === option.value}
              onClick={() => setTheme(option.value)}
            >
              {option.label}
            </Button>
          ))}
        </div>
      </header>

      <Alert className="bg-warning text-warning-foreground">
        <AlertTitle>Your email is not verified yet</AlertTitle>
        <AlertDescription className="text-warning-foreground">
          Verify it in Settings to invite people to your boards.
        </AlertDescription>
      </Alert>

      <Card>
        <CardHeader>
          <CardTitle>Create a board</CardTitle>
          <CardDescription>Fields, buttons and badges.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="title">Board title</Label>
            <Input id="title" defaultValue="Website redesign" />
          </div>
          <div className="space-y-2">
            <Label htmlFor="description">Description</Label>
            <Textarea id="description" placeholder="What is this board for?" />
          </div>
          <div className="space-y-2">
            <Label htmlFor="sort">Sort my boards by</Label>
            <Select defaultValue="last_activity">
              <SelectTrigger id="sort" className="w-64">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="last_activity">Last activity</SelectItem>
                <SelectItem value="name">Name</SelectItem>
                <SelectItem value="created">Date created</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="flex flex-wrap gap-3">
            <Button>Create board</Button>
            <Button variant="outline">Cancel</Button>
            <Button variant="secondary">Secondary</Button>
            <Button variant="destructive">Delete board</Button>
            <Button variant="ghost">Ghost</Button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {ROLES.map((role) => (
              <Badge key={role}>{role}</Badge>
            ))}
            <Badge variant="warning">Not verified</Badge>
            {/* Initials, never photos: first letters of the first and last name. */}
            <div className="ml-3 flex -space-x-2">
              {['HN', 'SA', 'LK'].map((initials) => (
                <Avatar key={initials} className="border-2 border-card">
                  <AvatarFallback>{initials}</AvatarFallback>
                </Avatar>
              ))}
            </div>
          </div>
        </CardContent>
      </Card>

      <Dialog>
        <DialogTrigger asChild>
          <Button variant="outline">Open a dialog</Button>
        </DialogTrigger>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete this card?</DialogTitle>
            <DialogDescription>
              This cannot be undone. Press Escape or the X to close it.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="destructive">Delete card</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </main>
  )
}
