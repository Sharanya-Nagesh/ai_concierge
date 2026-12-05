import { useEffect, useState } from 'react';
import {
  Activity, ArrowUpRight, Brain, BookOpen, FileText, FolderOpen, ListTodo,
  MessageCircle, Plus, Search, Send, Settings, Sparkles, ChevronDown,
  Clock3, Globe2, Check,
} from 'lucide-react';
import { checkHealth, createConversation, sendChatMessage } from './lib/api';

type Page = 'Chat' | 'Documents' | 'Planner' | 'Recommendations' | 'Memory' | 'Settings';
type Msg = { role: 'assistant' | 'user'; text: string };
const nav: { name: Page; icon: typeof MessageCircle }[] = [
  { name: 'Chat', icon: MessageCircle }, { name: 'Documents', icon: FolderOpen },
  { name: 'Planner', icon: ListTodo }, { name: 'Recommendations', icon: Sparkles },
  { name: 'Memory', icon: Brain }, { name: 'Settings', icon: Settings },
];
const welcome: Msg = {
  role: 'assistant',
  text: "Hi there! I'm your AI Concierge. I can help you learn, plan your day, and work with your documents. What would you like to focus on?",
};

export default function App() {
  const [page, setPage] = useState<Page>('Chat');
  const [online, setOnline] = useState(false);
  const [draft, setDraft] = useState('');
  const [msgs, setMsgs] = useState<Msg[]>([welcome]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => { checkHealth().then(setOnline); }, []);

  function startNewConversation() {
    setPage('Chat');
    setConversationId(null);
    setMsgs([welcome]);
    setDraft('');
    setError('');
  }

  async function send() {
    const message = draft.trim();
    if (!message || busy) return;

    setDraft('');
    setError('');
    setMsgs((current) => [...current, { role: 'user', text: message }]);
    setBusy(true);

    try {
      let activeConversationId = conversationId;
      if (!activeConversationId) {
        activeConversationId = await createConversation(message.slice(0, 60) || 'New conversation');
        setConversationId(activeConversationId);
      }
      const response = await sendChatMessage(activeConversationId, message);
      setMsgs((current) => [...current, { role: 'assistant', text: response.assistant_message }]);
      setOnline(true);
    } catch (cause) {
      const messageText = cause instanceof Error ? cause.message : 'Something went wrong while contacting AI Concierge.';
      setError(messageText);
      setOnline(false);
    } finally {
      setBusy(false);
    }
  }

  return <div className="shell">
    <aside className="sidebar">
      <div className="brand"><span className="logo"><Sparkles size={18}/></span><div><b>AI Concierge</b><small>Your personal workspace</small></div></div>
      <button className="new" onClick={startNewConversation}><Plus size={16}/> New conversation</button>
      <div className="search"><Search size={15}/> Search workspace</div>
      <small className="label">WORKSPACE</small>
      <nav>{nav.map(({ name, icon: Icon }) => <button key={name} className={page === name ? 'active' : ''} onClick={() => setPage(name)}><Icon size={17}/>{name}</button>)}</nav>
      <small className="label recent">RECENT</small>
      {conversationId && <div className="recent-item"><MessageCircle size={14}/>Current conversation</div>}
      <div className="profile"><span className="avatar">A</span><div><b>AI Concierge</b><small>Local Ollama</small></div></div>
    </aside>

    <main>
      <header><span>Workspace　/　<b>{page}</b></span><span className={online ? 'status on' : 'status'}><i/> {online ? 'API connected' : 'API offline'} <button title="Check API status" onClick={() => checkHealth().then(setOnline)}><Activity size={17}/></button></span></header>
      {page === 'Chat' ? <section className="chat">
        <div className="chat-head"><h2>AI Concierge chat</h2><p>Your thoughts, plans, and learning — all in one place.</p></div>
        <div className="messages"><div className="today">Today</div>
          {msgs.map((m, i) => <article className={m.role} key={`${i}-${m.role}`}>
            {m.role === 'assistant' && <span className="ai-icon"><Sparkles size={15}/></span>}
            <div className="bubble"><strong>{m.role === 'assistant' ? <>AI Concierge <em>AI</em></> : 'You'}</strong><p>{m.text}</p>
              {i === 0 && m.role === 'assistant' && <div className="suggestions">{['Plan my week', 'Learn something', 'Summarize my notes'].map((s, j) => <button key={s} onClick={() => setDraft(['Help me plan my week', 'Help me understand a topic', 'Summarize my notes'][j])}>{[<Clock3 size={15}/>, <BookOpen size={15}/>, <FileText size={15}/>][j]} {s} <ArrowUpRight size={13}/></button>)}</div>}
            </div>
          </article>)}
          {busy && <article className="assistant"><span className="ai-icon"><Sparkles size={15}/></span><div className="bubble"><strong>AI Concierge <em>AI</em></strong><p>Thinking…</p></div></article>}
          <div aria-live="polite">{error && <div className="error-message">{error}</div>}</div>
        </div>
        <div className="compose"><textarea value={draft} onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void send(); } }} placeholder="Message AI Concierge..." disabled={busy}/>
          <div className="compose-bottom"><span><button type="button" title="Attachments are not connected yet"><Plus size={14}/> Attach</button><button type="button" title="Language selection coming soon"><Globe2 size={14}/> Language <ChevronDown size={12}/></button></span><button className="send" onClick={() => void send()} disabled={!draft.trim() || busy}><Send size={15}/></button></div>
        </div><p className="disclaimer">AI Concierge can make mistakes. Check important information.</p>
      </section> : <section className="feature"><div className="feature-icon">{(() => { const Icon = nav.find((n) => n.name === page)?.icon ?? Sparkles; return <Icon size={24}/>; })()}</div><h1>{page === 'Documents' ? 'Your documents' : page === 'Planner' ? 'Your planner' : page === 'Memory' ? 'Your memory' : page}</h1><p>{page === 'Documents' ? 'Bring your notes and PDFs into your learning workspace.' : page === 'Planner' ? 'Turn your goals into a clear, manageable plan.' : page === 'Memory' ? 'Review and manage what AI Concierge remembers about you.' : 'Your workspace, organized around your goals.'}</p><div className="empty"><div className="feature-icon"><Sparkles size={24}/></div><h3>{page === 'Documents' ? 'Your library is ready' : page === 'Planner' ? 'Make space for what matters' : page === 'Memory' ? 'Nothing saved yet' : `Welcome to ${page}`}</h3><p>This screen is scaffolded. We’ll connect it to the corresponding backend API next.</p><button onClick={() => setPage('Chat')}>Go to chat <ArrowUpRight size={14}/></button></div></section>}
    </main>

    <aside className="context"><header>Workspace context</header><section><h4><Brain size={15}/> Remembered preferences <button onClick={() => setPage('Memory')}>View</button></h4><div className="context-card"><span className="round"><Brain size={18}/></span><b>Your preferences, your control</b><p>AI Concierge can remember useful preferences and goals as you chat.</p><button onClick={() => setPage('Memory')}>Manage memory <ArrowUpRight size={13}/></button></div></section><section><h4><FileText size={15}/> Sources</h4><div className="soft"><FolderOpen size={17}/> Sources appear here when documents are used.</div></section><section><h4><ListTodo size={15}/> Up next <button onClick={() => setPage('Planner')}>Planner</button></h4><div className="soft"><Check size={15}/> No tasks scheduled yet</div></section><footer>✦ Thoughtfully designed for focus</footer></aside>
  </div>;
}
