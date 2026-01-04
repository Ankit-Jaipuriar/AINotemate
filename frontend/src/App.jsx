import React from 'react';
import LiveSession from './components/LiveSession';

function App() {
  return (
    <div className="min-h-screen bg-gray-900 text-white font-sans selection:bg-indigo-500 selection:text-white">
      <header className="p-4 border-b border-gray-800 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-indigo-500 to-purple-500 flex items-center justify-center font-bold text-lg">
            A
          </div>
          <h1 className="text-xl font-semibold tracking-tight">AI-Notemate <span className="text-xs ml-2 px-2 py-0.5 rounded-full bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">Real-Time</span></h1>
        </div>
      </header>
      <main className="container mx-auto p-4 md:p-6 lg:h-[calc(100vh-80px)]">
        <LiveSession />
      </main>
    </div>
  );
}

export default App;
