import { roger } from './api/client'
import { ChatView } from './components/ChatView'
import { Hero } from './components/Hero'
import { View } from './components/View'
import { useConversation } from './hooks/useConversation'

export default function App() {
  const conversation = useConversation(roger)
  const started = conversation.turns.length > 0

  return (
    <main className="relative h-full">
      <View label="Where to?" visible={!started}>
        <Hero onStart={conversation.send} />
      </View>
      <View label="Conversation with Roger" visible={started}>
        <ChatView conversation={conversation} onStartOver={conversation.reset} />
      </View>
    </main>
  )
}
