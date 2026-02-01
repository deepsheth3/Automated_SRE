'use client';

import React, { useState, useEffect, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
    AlertCircle,
    CheckCircle,
    Terminal,
    Search,
    Database,
    Brain,
    ArrowRight,
    ShieldCheck,
    Activity,
    Sparkles,
    Copy,
    Zap,
    Eye,
    Award,
    TrendingUp
} from 'lucide-react';
import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

// --- Utils ---
function cn(...inputs: ClassValue[]) {
    return twMerge(clsx(inputs));
}

// --- Neubird Color Palette ---
const COLORS = {
    primary: '#008470',      // Deep Teal
    accent: '#FF5C35',       // Vibrant Orange
    dark: '#002B36',         // Navy/Charcoal
    darkLight: '#073642',    // Slightly lighter navy
    surface: '#0D4A4A',      // Teal-tinted surface
    text: '#FFFFFF',
    textMuted: '#93A1A1',
    success: '#2AA198',
    warning: '#B58900',
    error: '#DC322F',
};

// --- Icons Map ---
const STEP_ICONS: Record<string, React.ReactNode> = {
    'init': <AlertCircle className="w-5 h-5 text-orange-400" />,
    'rag_search': <Search className="w-5 h-5 text-teal-400" />,
    'rag_match': <Database className="w-5 h-5 text-emerald-400" />,
    'multiple_matches': <TrendingUp className="w-5 h-5 text-purple-400" />,
    'analysis': <Brain className="w-5 h-5 text-purple-400" />,
    'hypothesis': <Zap className="w-5 h-5 text-yellow-400" />,
    'tool_use': <Terminal className="w-5 h-5 text-cyan-400" />,
    'conclusion': <CheckCircle className="w-5 h-5 text-teal-400" />,
    'resolution': <ShieldCheck className="w-5 h-5 text-emerald-400" />,
    'verification': <Eye className="w-5 h-5 text-blue-400" />,
    'learning': <Database className="w-5 h-5 text-indigo-400" />,
    'complete': <CheckCircle className="w-5 h-5 text-emerald-400" />
};

interface LogEntry {
    type: string;
    step: string;
    message: string;
    timestamp: string;
    id: string;
}

interface Match {
    rank: number;
    resolution: string;
    confidence: number;
    incident_id: string;
}

export default function IncidentDashboard() {
    const [stackTrace, setStackTrace] = useState<string>('');
    const [incidentId, setIncidentId] = useState<string>('inc-' + Math.floor(Math.random() * 1000));
    const [logs, setLogs] = useState<LogEntry[]>([]);
    const [status, setStatus] = useState<'idle' | 'running' | 'resolved'>('idle');
    const [isConnected, setIsConnected] = useState(false);
    const [solution, setSolution] = useState<string | null>(null);
    const [multipleMatches, setMultipleMatches] = useState<Match[]>([]);
    const [copied, setCopied] = useState<number | null>(null);

    const logsEndRef = useRef<HTMLDivElement>(null);

    useEffect(() => {
        logsEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }, [logs]);

    const startInvestigation = async () => {
        setLogs([]);
        setSolution(null);
        setMultipleMatches([]);
        setStatus('running');
        setCopied(null);

        const newId = 'inc-' + Math.floor(Math.random() * 10000);
        setIncidentId(newId);

        try {
            await fetch('http://localhost:8000/api/v1/incidents', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    id: newId,
                    title: 'User Reported Incident',
                    stack_trace: stackTrace
                })
            });

            const evtSource = new EventSource(`http://localhost:8000/api/v1/stream/${newId}`);

            evtSource.onopen = () => setIsConnected(true);

            evtSource.onmessage = (event) => {
                try {
                    const data = JSON.parse(event.data);

                    // Handle multiple matches event
                    if (data.type === 'multiple_matches' && data.matches) {
                        setMultipleMatches(data.matches);
                        // Also add a log entry
                        const entry = {
                            type: 'update',
                            step: 'multiple_matches',
                            message: `Found ${data.total_found} similar incidents in knowledge base`,
                            timestamp: data.timestamp,
                            id: Math.random().toString(36).substr(2, 9)
                        };
                        setLogs(prev => [...prev, entry]);
                        return;
                    }

                    const entry = { ...data, id: Math.random().toString(36).substr(2, 9) };
                    setLogs(prev => [...prev, entry]);

                    if (data.step === 'resolution') {
                        setSolution(data.message);
                        setStatus('resolved');
                    }
                    if (data.step === 'complete') {
                        setStatus('resolved');
                    }
                } catch (e) {
                    console.error("Parse error", e);
                }
            };

            evtSource.onerror = () => {
                setIsConnected(false);
                evtSource.close();
            };

        } catch (err) {
            console.error("Failed to start", err);
            setStatus('idle');
        }
    };

    const copySolution = (text: string, index: number) => {
        navigator.clipboard.writeText(text);
        setCopied(index);
        setTimeout(() => setCopied(null), 2000);
    };

    const getConfidenceColor = (confidence: number) => {
        if (confidence >= 70) return { bg: 'bg-emerald-500/20', text: 'text-emerald-400', border: 'border-emerald-500/40' };
        if (confidence >= 40) return { bg: 'bg-yellow-500/20', text: 'text-yellow-400', border: 'border-yellow-500/40' };
        return { bg: 'bg-orange-500/20', text: 'text-orange-400', border: 'border-orange-500/40' };
    };

    return (
        <div className="min-h-screen text-white font-sans" style={{ backgroundColor: COLORS.dark }}>
            {/* Header */}
            <header className="fixed top-0 w-full z-50 border-b border-white/10" style={{ backgroundColor: `${COLORS.dark}ee` }}>
                <div className="max-w-5xl mx-auto px-6 h-16 flex items-center justify-between">
                    <div className="flex items-center gap-3">
                        <div
                            className="w-10 h-10 rounded-xl flex items-center justify-center shadow-lg"
                            style={{ background: `linear-gradient(135deg, ${COLORS.primary}, ${COLORS.surface})` }}
                        >
                            <Eye className="w-6 h-6 text-white" />
                        </div>
                        <div>
                            <span className="font-bold text-lg tracking-tight">Neubird Agent</span>
                            <span className="ml-2 px-2 py-0.5 text-xs rounded-full" style={{ backgroundColor: COLORS.accent, color: 'white' }}>AI SRE</span>
                        </div>
                    </div>
                    <div className="flex items-center gap-4">
                        <div className={cn(
                            "px-3 py-1.5 rounded-full text-xs font-medium flex items-center gap-2 transition-all",
                            isConnected
                                ? "bg-teal-500/20 text-teal-300 border border-teal-500/30"
                                : "bg-white/5 text-gray-400 border border-white/10"
                        )}>
                            <span className={cn("w-2 h-2 rounded-full", isConnected ? "bg-teal-400 animate-pulse" : "bg-gray-500")} />
                            {isConnected ? "Agent Active" : "Standby"}
                        </div>
                    </div>
                </div>
            </header>

            <main className="pt-28 pb-20 max-w-5xl mx-auto px-6">

                {/* Hero Section */}
                <section className="mb-16 text-center">
                    <motion.div
                        initial={{ opacity: 0, y: 20 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ duration: 0.6 }}
                    >
                        <h1 className="text-4xl md:text-5xl lg:text-6xl font-extrabold mb-6 leading-tight">
                            <span style={{ color: COLORS.primary }}>Autonomous</span>{' '}
                            <span className="text-white">Incident Resolution</span>
                        </h1>
                        <p className="text-lg md:text-xl text-gray-400 mb-10 max-w-2xl mx-auto">
                            Paste your error log below and watch the <span style={{ color: COLORS.primary }}>Neubird Agent</span> analyze, diagnose, and resolve issues in real-time.
                        </p>
                    </motion.div>

                    {/* Input Card */}
                    <motion.div
                        initial={{ opacity: 0, y: 20 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ duration: 0.6, delay: 0.2 }}
                        className="max-w-3xl mx-auto"
                    >
                        <div
                            className="rounded-2xl p-6 shadow-2xl border border-white/10"
                            style={{ backgroundColor: COLORS.darkLight }}
                        >
                            <div className="flex items-center gap-2 mb-4">
                                <Terminal className="w-5 h-5" style={{ color: COLORS.primary }} />
                                <span className="text-sm font-semibold text-gray-300">Error Log Input</span>
                            </div>
                            <textarea
                                value={stackTrace}
                                onChange={(e) => setStackTrace(e.target.value)}
                                disabled={status === 'running'}
                                className="w-full h-36 rounded-xl p-4 text-sm font-mono focus:outline-none focus:ring-2 transition-all resize-none disabled:opacity-50"
                                style={{
                                    backgroundColor: COLORS.dark,
                                    color: COLORS.textMuted,
                                    borderColor: `${COLORS.primary}30`
                                }}
                                placeholder="Paste your stack trace, error log, or exception here..."
                            />
                            <div className="flex justify-end mt-4">
                                <button
                                    onClick={startInvestigation}
                                    disabled={status === 'running' || !stackTrace.trim()}
                                    className="group inline-flex items-center justify-center gap-2 px-8 py-3 rounded-xl font-bold text-base transition-all disabled:opacity-50 disabled:cursor-not-allowed hover:scale-105 active:scale-95"
                                    style={{
                                        backgroundColor: status === 'running' ? COLORS.primary : COLORS.accent,
                                        color: 'white',
                                        boxShadow: `0 0 30px -5px ${COLORS.accent}60`
                                    }}
                                >
                                    {status === 'running' ? (
                                        <>
                                            <span className="animate-spin">⟳</span> Investigating...
                                        </>
                                    ) : (
                                        <>
                                            Analyze Now <ArrowRight className="w-5 h-5 group-hover:translate-x-1 transition-transform" />
                                        </>
                                    )}
                                </button>
                            </div>
                        </div>
                    </motion.div>
                </section>

                {/* Multiple Solutions Cards */}
                <AnimatePresence>
                    {multipleMatches.length > 0 && (
                        <motion.section
                            initial={{ opacity: 0, y: -20 }}
                            animate={{ opacity: 1, y: 0 }}
                            exit={{ opacity: 0 }}
                            className="mb-10"
                        >
                            <div className="flex items-center gap-2 mb-4">
                                <TrendingUp className="w-5 h-5" style={{ color: COLORS.primary }} />
                                <span className="text-sm font-semibold text-gray-300">
                                    Similar Incidents Found ({multipleMatches.length})
                                </span>
                            </div>
                            <div className="grid gap-4">
                                {multipleMatches.map((match, index) => {
                                    const colors = getConfidenceColor(match.confidence);
                                    const isTopMatch = index === 0 && match.confidence >= 70;

                                    return (
                                        <motion.div
                                            key={match.incident_id}
                                            initial={{ opacity: 0, x: -20 }}
                                            animate={{ opacity: 1, x: 0 }}
                                            transition={{ delay: index * 0.1 }}
                                            className={cn(
                                                "relative rounded-2xl p-5 shadow-xl border transition-all hover:scale-[1.01]",
                                                isTopMatch ? "border-2" : "border",
                                                colors.border
                                            )}
                                            style={{
                                                backgroundColor: isTopMatch
                                                    ? `${COLORS.primary}15`
                                                    : COLORS.darkLight,
                                                boxShadow: isTopMatch
                                                    ? `0 0 40px -10px ${COLORS.primary}50`
                                                    : undefined
                                            }}
                                        >
                                            {/* Rank Badge */}
                                            <div className="flex items-start justify-between gap-4">
                                                <div className="flex items-start gap-4 flex-1">
                                                    <div
                                                        className={cn(
                                                            "shrink-0 w-10 h-10 rounded-xl flex items-center justify-center font-bold text-lg",
                                                            colors.bg, colors.text
                                                        )}
                                                    >
                                                        {isTopMatch ? (
                                                            <Award className="w-5 h-5" />
                                                        ) : (
                                                            `#${match.rank}`
                                                        )}
                                                    </div>
                                                    <div className="flex-1">
                                                        <div className="flex items-center gap-2 mb-2">
                                                            <span className={cn(
                                                                "text-xs font-bold px-2 py-1 rounded-full",
                                                                colors.bg, colors.text
                                                            )}>
                                                                {match.confidence}% match
                                                            </span>
                                                            {isTopMatch && (
                                                                <span
                                                                    className="text-xs font-bold px-2 py-1 rounded-full"
                                                                    style={{ backgroundColor: COLORS.primary, color: 'white' }}
                                                                >
                                                                    RECOMMENDED
                                                                </span>
                                                            )}
                                                        </div>
                                                        <p className={cn(
                                                            "leading-relaxed",
                                                            isTopMatch ? "text-white text-base font-medium" : "text-gray-300 text-sm"
                                                        )}>
                                                            {match.resolution}
                                                        </p>
                                                    </div>
                                                </div>
                                                <button
                                                    onClick={() => copySolution(match.resolution, index)}
                                                    className="shrink-0 p-3 rounded-xl transition-all hover:scale-105"
                                                    style={{ backgroundColor: `${COLORS.primary}30` }}
                                                    title="Copy to clipboard"
                                                >
                                                    {copied === index ? (
                                                        <CheckCircle className="w-5 h-5 text-emerald-400" />
                                                    ) : (
                                                        <Copy className="w-5 h-5 text-white" />
                                                    )}
                                                </button>
                                            </div>
                                        </motion.div>
                                    );
                                })}
                            </div>
                        </motion.section>
                    )}
                </AnimatePresence>

                {/* Single Solution Card (fallback for fresh analysis) */}
                <AnimatePresence>
                    {solution && multipleMatches.length === 0 && (
                        <motion.section
                            initial={{ opacity: 0, y: -20, scale: 0.95 }}
                            animate={{ opacity: 1, y: 0, scale: 1 }}
                            exit={{ opacity: 0, scale: 0.95 }}
                            className="mb-10"
                        >
                            <div
                                className="relative rounded-2xl p-6 shadow-2xl"
                                style={{
                                    backgroundColor: `${COLORS.primary}15`,
                                    border: `2px solid ${COLORS.primary}60`,
                                    boxShadow: `0 0 60px -15px ${COLORS.primary}40`
                                }}
                            >
                                <div
                                    className="absolute -top-3 left-6 px-4 py-1 rounded-full flex items-center gap-2 text-xs font-bold"
                                    style={{ backgroundColor: COLORS.primary, color: 'white' }}
                                >
                                    <Sparkles className="w-3 h-3" />
                                    RECOMMENDED FIX
                                </div>
                                <div className="flex items-start justify-between gap-4 mt-3">
                                    <div className="flex-1">
                                        <p className="text-xl font-semibold text-white leading-relaxed">
                                            {solution}
                                        </p>
                                    </div>
                                    <button
                                        onClick={() => copySolution(solution, -1)}
                                        className="shrink-0 p-3 rounded-xl transition-all hover:scale-105"
                                        style={{ backgroundColor: `${COLORS.primary}30` }}
                                        title="Copy to clipboard"
                                    >
                                        {copied === -1 ? (
                                            <CheckCircle className="w-5 h-5 text-emerald-400" />
                                        ) : (
                                            <Copy className="w-5 h-5 text-white" />
                                        )}
                                    </button>
                                </div>
                            </div>
                        </motion.section>
                    )}
                </AnimatePresence>

                {/* Agent Console */}
                <section
                    className="relative rounded-2xl overflow-hidden shadow-2xl"
                    style={{
                        backgroundColor: COLORS.darkLight,
                        border: `1px solid ${COLORS.primary}20`
                    }}
                >
                    {/* Console Header */}
                    <div
                        className="px-6 py-4 border-b flex items-center justify-between"
                        style={{ borderColor: `${COLORS.primary}20`, backgroundColor: `${COLORS.dark}80` }}
                    >
                        <div className="flex items-center gap-3">
                            <div className="flex gap-1.5">
                                <span className="w-3 h-3 rounded-full bg-red-500/80" />
                                <span className="w-3 h-3 rounded-full bg-yellow-500/80" />
                                <span className="w-3 h-3 rounded-full bg-green-500/80" />
                            </div>
                            <span className="text-sm font-mono text-gray-400">neubird-agent-console</span>
                        </div>
                        <div className="flex items-center gap-2">
                            <Activity className="w-4 h-4" style={{ color: COLORS.primary }} />
                            <span className="text-xs text-gray-500">Real-time Analysis Feed</span>
                        </div>
                    </div>

                    {/* Empty State */}
                    {logs.length === 0 && (
                        <div className="flex flex-col items-center justify-center py-20 text-gray-600">
                            <Eye className="w-16 h-16 mb-4 opacity-20" style={{ color: COLORS.primary }} />
                            <p className="text-lg">Neubird Agent is ready.</p>
                            <p className="text-sm text-gray-500">Paste an error above to begin analysis.</p>
                        </div>
                    )}

                    {/* Logs */}
                    <div className="p-6 space-y-3 font-mono text-sm max-h-[500px] overflow-y-auto scrollbar-hide">
                        <AnimatePresence>
                            {logs.map((log) => (
                                <motion.div
                                    key={log.id}
                                    initial={{ opacity: 0, x: -20 }}
                                    animate={{ opacity: 1, x: 0 }}
                                    transition={{ duration: 0.3 }}
                                    className={cn(
                                        "flex gap-4 p-4 rounded-xl border transition-all",
                                        log.step === 'rag_match' && "border-emerald-500/30 bg-emerald-900/20",
                                        log.step === 'multiple_matches' && "border-purple-500/30 bg-purple-900/20",
                                        log.step === 'resolution' && `border-[${COLORS.primary}]/40 bg-teal-900/20`,
                                        log.step === 'learning' && "border-purple-500/30 bg-purple-900/20",
                                        log.step === 'complete' && "border-teal-500/30 bg-teal-900/20",
                                        !['rag_match', 'multiple_matches', 'resolution', 'learning', 'complete'].includes(log.step) && "border-white/5 bg-white/5"
                                    )}
                                >
                                    <div className="mt-0.5 shrink-0">
                                        {STEP_ICONS[log.step] || <Activity className="w-4 h-4 text-gray-500" />}
                                    </div>
                                    <div className="flex-1">
                                        <div className="flex items-center gap-2 mb-1">
                                            <span
                                                className="text-[10px] uppercase tracking-wider font-bold px-2 py-0.5 rounded"
                                                style={{ backgroundColor: `${COLORS.primary}30`, color: COLORS.primary }}
                                            >
                                                {log.step.replace('_', ' ')}
                                            </span>
                                        </div>
                                        <p className={cn(
                                            "leading-relaxed",
                                            log.step === 'resolution' ? "text-white font-semibold text-base" : "text-gray-300"
                                        )}>
                                            {log.message}
                                        </p>
                                    </div>
                                </motion.div>
                            ))}
                        </AnimatePresence>
                        <div ref={logsEndRef} />
                    </div>
                </section>

            </main>

            {/* Footer */}
            <footer className="border-t py-6 text-center" style={{ borderColor: `${COLORS.primary}20`, backgroundColor: `${COLORS.dark}80` }}>
                <p className="text-sm text-gray-500">
                    Powered by <span style={{ color: COLORS.primary }} className="font-semibold">Neubird Agent</span> • Agentic AI SRE
                </p>
            </footer>
        </div>
    );
}
