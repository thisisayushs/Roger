import { useEffect, useState } from 'react'
import { roger, type Booking } from './api/client'
import { ChatView } from './components/ChatView'
import { Confirmation } from './components/Confirmation'
import { Hero } from './components/Hero'
import { View } from './components/View'
import { useConversation } from './hooks/useConversation'

/** Lets Roger's "done" reply land before the confirmation takes over. */
const CONFIRMATION_DELAY = 1400

export default function App() {
  const conversation = useConversation(roger)
  const { turns, booking, send, reset } = conversation
  // The booking on the confirmation screen. It stays mounted after going back to
  // the chat, so the view fades out with its content instead of going blank.
  const [shown, setShown] = useState<Booking>()
  const [confirming, setConfirming] = useState(false)

  useEffect(() => {
    if (!booking) return
    const timer = setTimeout(() => {
      setShown(booking)
      setConfirming(true)
    }, CONFIRMATION_DELAY)
    return () => clearTimeout(timer)
  }, [booking])

  const view = confirming && shown ? 'done' : turns.length > 0 ? 'chat' : 'hero'

  function startOver() {
    setConfirming(false)
    reset()
  }

  return (
    <main className="relative h-full">
      <View label="Where to?" visible={view === 'hero'}>
        <Hero onStart={send} />
      </View>
      <View label="Conversation with Roger" visible={view === 'chat'}>
        <ChatView conversation={conversation} onStartOver={startOver} />
      </View>
      <View label="Booking confirmation" visible={view === 'done'}>
        {shown && <Confirmation booking={shown} onBack={() => setConfirming(false)} onPlanAnother={startOver} />}
      </View>
    </main>
  )
}
