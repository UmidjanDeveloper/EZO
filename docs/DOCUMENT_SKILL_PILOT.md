# Awesome LLM Apps katalogi va Hujjatlar agenti piloti

Katalog README faylidagi 125 ta ro‘yxat yozuvi bo‘yicha baholandi. Bu moslik tahlili. Har bir tashqi demo alohida ishga tushirib sinalmagan.
[Upstream katalog](https://github.com/Shubhamsaboo/awesome-llm-apps#-browse-all-templates)

Hamroh’da qidiruv yo‘naltirishini sinovdan o‘tkazadigan `scripts/self_improve.py`, Hujjatlar agenti, veb qidiruv baholashlari va manbalarni raqamlash mavjud. Hujjat piloti mavjud yo‘riqnomadan boshlanadi va iqtibosni manba parchasi bilan tekshiradi.

## Pilotni ishga tushirish

```bash
cd apps/api
uv run python -m ezo_api.evals.document_skill --demo
```

Demo simulyatsiya. Haqiqiy model baholashi uchun `GEMINI_API_KEY` muhit o‘zgaruvchisi va `--gemini-model <model>` kerak. Bir optimallashtirish urinishida 19 tagacha so‘rov ketadi. So‘rovlar faqat repodagi sun’iy hujjat parchalaridan foydalanadi. Hisobot terminalga JSON shaklida chiqadi.

Taklif rivojlantirish to‘plamida kamida bitta qo‘shimcha savoldan o‘tsa va oldin o‘tgan hech bir savol, jumladan alohida tekshiruv to‘plamidagilar buzilmasa, ko‘rib chiqishga tayyor deb belgilanadi. Modelga baholash javoblari berilmaydi. Bu tajriba hujjatni olish, OCR yoki Chat UI orqali oqim sifatini o‘lchamaydi. `ready_for_review` natijasi o‘zgarishni amaldagi promptga o‘zi qo‘llamaydi.

[Self-Improving Agent Skills](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/agent_skills/self-improving-agent-skills)

## Katalog bo‘yicha tavsiya

### 🧩 Agent Skills

- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [⚰️ Project Graveyard](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/agent_skills/project-graveyard/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [👁️ First Reader](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/agent_skills/first-reader/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🔭 Scope Creep Detector](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/agent_skills/scope-creep-detector/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🏺 Commit Archaeologist](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/agent_skills/commit-archaeologist/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🩺 Dependency Doctor](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/agent_skills/dependency-doctor/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🧠 Advisor Orchestrator Worker](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/agent_skills/advisor-orchestrator-worker/)
- Keyin · og‘zaki brifdan topshiriq loyihasi. [🎙️ Thinking Out Loud](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/agent_skills/thinking-out-loud/)
- Pilot · agent yo‘riqnomasini baholash sikli. [♾️ Self-Improving Agent Skills](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/agent_skills/self-improving-agent-skills/)
### 🛠️ Standalone Apps & Tools

- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [✏️ ExcaliFlow - Hand-Drawn Diagrams with Live Animated Flows & MCP App](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/excaliflow/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🪡 Needle - A New Way to Find](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/needle/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🌀 Ripple - Change One Thing, Find What Else Needs to Change](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/ripple/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [📺 Take Back Your TV](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/take-back-your-tv/)
### 🌱 Starter AI Agents

- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🎙️ AI Blog to Podcast Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/starter_ai_agents/ai_blog_to_podcast_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [❤️‍🩹 AI Breakup Recovery Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/starter_ai_agents/ai_breakup_recovery_agent/)
- Qiyoslash · jadval tahlili mavjud. [📊 AI Data Analysis Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/starter_ai_agents/ai_data_analysis_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🩻 AI Medical Imaging Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/starter_ai_agents/ai_medical_imaging_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [😂 AI Meme Generator Agent (Browser)](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/starter_ai_agents/ai_meme_generator_agent_browseruse/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🎵 AI Music Generator Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/starter_ai_agents/ai_music_generator_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🛫 AI Travel Agent (Local & Cloud)](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/starter_ai_agents/ai_travel_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [💸 AI x402 Paying Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/starter_ai_agents/ai_x402_paying_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [✨ Gemini Multimodal Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/starter_ai_agents/multimodal_ai_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🔄 Mixture of Agents](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/starter_ai_agents/mixture_of_agents/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [📊 xAI Finance Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/starter_ai_agents/xai_finance_agent/)
- Qiyoslash · Tadqiqot agenti va Research Missions mavjud. [🔍 OpenAI Research Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/starter_ai_agents/openai_research_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🕸️ Web Scraping AI Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/starter_ai_agents/web_scraping_ai_agent/)
### 🚀 Advanced AI Agents

- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🏚️ 🍌 AI Home Renovation Agent with Nano Banana Pro](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/ai_home_renovation_agent)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🧠 DevPulse AI - Multi-Agent Signal Intelligence](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/devpulse_ai/)
- Qiyoslash · Tadqiqot agenti va Research Missions mavjud. [🔍 AI Deep Research Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/single_agent_apps/ai_deep_research_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [📊 AI VC Due Diligence Agent Team](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/agent_teams/ai_vc_due_diligence_agent_team)
- Qiyoslash · Tadqiqot agenti va Research Missions mavjud. [🔬 AI Research Planner & Executor (Google Interactions API)](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/single_agent_apps/research_agent_gemini_interaction_api)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🤝 AI Consultant Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/single_agent_apps/ai_consultant_agent)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🏗️ AI System Architect Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/single_agent_apps/ai_system_architect_r1/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [💰 AI Financial Coach Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/ai_financial_coach_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🎬 AI Movie Production Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/single_agent_apps/ai_movie_production_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [📈 AI Investment Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/single_agent_apps/ai_investment_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [📡 Earnings Call Analyst Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/single_agent_apps/earnings_call_analyst_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🏋️‍♂️ AI Health & Fitness Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/single_agent_apps/ai_health_fitness_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🚀 AI Product Launch Intelligence Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/product_launch_intelligence_agent)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🔍 AI Fraud Investigation Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/single_agent_apps/ai_fraud_investigation_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🗞️ AI Journalist Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/single_agent_apps/ai_journalist_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🧠 AI Mental Wellbeing Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/ai_mental_wellbeing_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [📑 AI Meeting Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/single_agent_apps/ai_meeting_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🧬 AI Self-Evolving Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/ai_self_evolving_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [👨🏻‍💼 AI Sales Intelligence Agent Team](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/agent_teams/ai_sales_intelligence_agent_team)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🎧 AI Social Media News and Podcast Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/ai_news_and_podcast_agents/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🌐 Openwork - Open Browser Automation Agent](https://github.com/accomplish-ai/coworker)
- Keyin · amallar auditi, mavjud AgentRun bilan solishtirish. [🛡️ Trust-Gated Multi-Agent Research Team](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/trust_gated_agent_team/)
### 🛰️ Always-on Agents

- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [📰 Always-on Hacker News Briefing Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/always_on_agents/always_on_hn_briefing_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [📡 Release Radar Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/always_on_agents/release_radar_agent/)
### 🤝 Multi-agent Teams

- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🧲 AI Competitor Intelligence Agent Team](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/agent_teams/ai_competitor_intelligence_agent_team/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [💲 AI Finance Agent Team](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/agent_teams/ai_finance_agent_team/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🎨 AI Game Design Agent Team](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/agent_teams/ai_game_design_agent_team/)
- Qiyoslash · Tadqiqot agenti va Research Missions mavjud. [🧭 AG2 Adaptive Research Team](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/agent_teams/ag2_adaptive_research_team/)
- Qiyoslash · Huquqiy izlanish mavjud. [👨‍⚖️ AI Legal Agent Team (Cloud & Local)](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/agent_teams/ai_legal_agent_team/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [💼 AI Recruitment Agent Team](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/agent_teams/ai_recruitment_agent_team/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🏠 AI Real Estate Agent Team](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/agent_teams/ai_real_estate_agent_team)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [👨‍💼 AI Services Agency (CrewAI)](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/agent_teams/ai_services_agency/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [👨‍🏫 AI Teaching Agent Team](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/agent_teams/ai_teaching_agent_team/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [💻 Multimodal Coding Agent Team](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/agent_teams/multimodal_coding_agent_team/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [✨ Multimodal Design Agent Team](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/agent_teams/multimodal_design_agent_team/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🎨 🍌 Multimodal UI/UX Feedback Agent Team](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/agent_teams/multimodal_uiux_feedback_agent_team/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🌏 AI Travel Planner Agent Team](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/agent_teams/ai_travel_planner_agent_team/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [⚖️ LLM Panel Agent Team](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/multi_agent_apps/agent_teams/llm_panel_agent_team/)
### 🗣️ Voice AI Agents

- Keyinga · Live Talk integratsiyasi mavjud. [🗣️ AI Audio Tour Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/voice_ai_agents/ai_audio_tour_agent/)
- Keyin · ovozli suhbatda hujjatlarga tayangan javob. [📞 Customer Support Voice Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/voice_ai_agents/customer_support_voice_agent/)
- Keyinga · Live Talk integratsiyasi mavjud. [🛡️ Insurance Claim Live Agent Team](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/voice_ai_agents/insurance_claim_live_agent_team/)
- Mos mexanizm bor · mavjud Live Talk va hujjat qidiruvini baholash. [🔊 Voice RAG Agent (OpenAI SDK)](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/voice_ai_agents/voice_rag_openaisdk/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🎙️ OpenSource Voice Dictation Agent (Wispr Flow clone)](https://github.com/akshayaggarwal99/jarvis-ai-assistant)
### 🖼️ Generative UI and Agentic Frontends

- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🗂️ Generative UI Starter Project](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/generative_ui_agents/generative-ui-starter-project/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🪙 AI Financial Coach Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/generative_ui_agents/ai-financial-coach-agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [📊 AI Dashboard Canvas Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/generative_ui_agents/ai-dashboard-canvas-agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🛠️ AI MCP App Builder](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/generative_ui_agents/ai-mcp-app-builder/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [✈️ MCP Apps Generative UI Showcase](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/generative_ui_agents/mcp-apps-generative-ui-showcase/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🎛️ AI Shadcn Component Generator](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/generative_ui_agents/ai-shadcn-component-generator/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🔍 AI Deep Research Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/generative_ui_agents/ai-deep-research-agent/)
### 🎮 Autonomous Game-Playing Agents

- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🎮 AI 3D Pygame Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/autonomous_game_playing_agent_apps/ai_3dpygame_r1/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [♜ AI Chess Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/autonomous_game_playing_agent_apps/ai_chess_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🎲 AI Tic-Tac-Toe Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/autonomous_game_playing_agent_apps/ai_tic_tac_toe_agent/)
### ♾️ MCP AI Agents

- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [♾️ Browser MCP Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/mcp_ai_agents/browser_mcp_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🐙 GitHub MCP Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/mcp_ai_agents/github_mcp_agent/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [📑 Notion MCP Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/mcp_ai_agents/notion_mcp_agent)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🌍 AI Travel Planner MCP Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/mcp_ai_agents/ai_travel_planner_mcp_agent_team)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🔀 Multi-MCP Agent Router](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/mcp_ai_agents/multi_mcp_agent_router/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🔌 OpenAI Remote MCP Tool Bridge](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/mcp_ai_agents/openai_remote_mcp_bridge/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [📦 Dependency Upgrade Advisor](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/mcp_ai_agents/dependency_upgrade_advisor/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [✏️ ExcaliFlow MCP App](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/excaliflow/)
### 📀 RAG (Retrieval Augmented Generation)

- Qiyoslash · Hamroh’da qidiruv va manba qatlami bor. [🔥 Agentic RAG with Embedding Gemma](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/agentic_rag_embedding_gemma)
- Qiyoslash · Hamroh’da qidiruv va manba qatlami bor. [🧐 Agentic RAG with Reasoning](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/agentic_rag_with_reasoning/)
- Qiyoslash · Hamroh’da qidiruv va manba qatlami bor. [📰 AI Blog Search (RAG)](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/ai_blog_search/)
- Qiyoslash · Hamroh’da qidiruv va manba qatlami bor. [🔍 Autonomous RAG](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/autonomous_rag/)
- Qiyoslash · Hamroh’da qidiruv va manba qatlami bor. [🔄 Contextual AI RAG Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/contextualai_rag_agent/)
- Keyin · dalil yetishmaganda qayta qidiruv. [🔄 Corrective RAG (CRAG)](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/corrective_rag/)
- Pilot · manba va aynan iqtibosni tekshirish. [📎 Typed Agentic RAG with Pydantic AI](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/agentic_typed_rag_pydanticai/)
- Qiyoslash · Hamroh’da qidiruv va manba qatlami bor. [🐋 Deepseek Local RAG Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/deepseek_local_rag_agent/)
- Qiyoslash · Hamroh’da qidiruv va manba qatlami bor. [🤔 Gemini Agentic RAG](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/gemini_agentic_rag/)
- Qiyoslash · Hamroh’da qidiruv va manba qatlami bor. [👀 Hybrid Search RAG (Cloud)](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/hybrid_search_rag/)
- Qiyoslash · Hamroh’da qidiruv va manba qatlami bor. [🔄 Llama 3.1 Local RAG](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/llama3.1_local_rag/)
- Keyin · o‘zbekcha hujjatlarda lokal qidiruv sifati. [🖥️ Local Hybrid Search RAG](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/local_hybrid_search_rag/)
- Qiyoslash · Hamroh’da qidiruv va manba qatlami bor. [🧬 Multimodal Agentic RAG](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/multimodal_agentic_rag/)
- Qiyoslash · Hamroh’da qidiruv va manba qatlami bor. [🦙 Local RAG Agent](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/local_rag_agent/)
- Qiyoslash · Hamroh’da qidiruv va manba qatlami bor. [🧩 RAG-as-a-Service](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/rag-as-a-service/)
- Qiyoslash · Hamroh’da qidiruv va manba qatlami bor. [✨ RAG Agent with Cohere](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/rag_agent_cohere/)
- Qiyoslash · Hamroh’da qidiruv va manba qatlami bor. [⛓️ Basic RAG Chain](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/rag_chain/)
- Qiyoslash · Hamroh’da qidiruv va manba qatlami bor. [📠 RAG with Database Routing](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/rag_database_routing/)
- Qiyoslash · Hamroh’da qidiruv va manba qatlami bor. [🖼️ Vision RAG](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/vision_rag/)
- Pilot · xatolar tasnifi. [🩺 RAG Failure Diagnostics Clinic](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/rag_failure_diagnostics_clinic/)
- Keyin · bir nechta hujjatdagi bog‘liq dalillar. [🕸️ Knowledge Graph RAG with Citations](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/rag_tutorials/knowledge_graph_rag_citations/)
### 💾 LLM Apps with Memory

- Qiyoslash · Hamroh’da suhbat va foydalanuvchi xotirasi bor. [💾 AI ArXiv Agent with Memory](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/llm_apps_with_memory_tutorials/ai_arxiv_agent_memory/)
- Qiyoslash · Hamroh’da suhbat va foydalanuvchi xotirasi bor. [🛩️ AI Travel Agent with Memory](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/llm_apps_with_memory_tutorials/ai_travel_agent_memory/)
- Qiyoslash · Hamroh’da suhbat va foydalanuvchi xotirasi bor. [💬 Llama3 Stateful Chat](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/llm_apps_with_memory_tutorials/llama3_stateful_chat/)
- Qiyoslash · Hamroh’da suhbat va foydalanuvchi xotirasi bor. [📝 LLM App with Personalized Memory](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/llm_apps_with_memory_tutorials/llm_app_personalized_memory/)
- Qiyoslash · Hamroh’da suhbat va foydalanuvchi xotirasi bor. [🗄️ Local ChatGPT Clone with Memory](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/llm_apps_with_memory_tutorials/local_chatgpt_with_memory/)
- Qiyoslash · Hamroh’da suhbat va foydalanuvchi xotirasi bor. [🧠 Multi-LLM Application with Shared Memory](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/llm_apps_with_memory_tutorials/multi_llm_memory/)
### 💬 Chat with X

- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [💬 Chat with GitHub (GPT & Llama3)](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/chat_with_X_tutorials/chat_with_github/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [📨 Chat with Gmail](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/chat_with_X_tutorials/chat_with_gmail/)
- Qiyoslash · Hujjatlar agenti mavjud. [📄 Chat with PDF (GPT & Llama3)](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/chat_with_X_tutorials/chat_with_pdf/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [📚 Chat with Research Papers (ArXiv) (GPT & Llama3)](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/chat_with_X_tutorials/chat_with_research_papers/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [📝 Chat with Substack](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/chat_with_X_tutorials/chat_with_substack/)
- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [📽️ Chat with YouTube Videos](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/chat_with_X_tutorials/chat_with_youtube_videos/)
### 🎯 LLM Optimization Tools

- Hozircha navbatda yo‘q · hujjatlar pilotiga bevosita aloqasi kam. [🎯 Toonify Token Optimization](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/llm_optimization_tools/toonify_token_optimization/)
- Keyin · dalil yo‘qotish va token sarfi sinovi. [🧠 Headroom Context Optimization](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/llm_optimization_tools/headroom_context_optimization/)
### 🔧 LLM Fine-tuning

- Keyinga · model o‘qitish alohida loyiha. [🦥 Gemma 3 Fine-tuning](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/llm_finetuning_tutorials/gemma3_finetuning/)
- Keyinga · model o‘qitish alohida loyiha. [🦙 Llama 3.2 Fine-tuning](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_llm_apps/llm_finetuning_tutorials/llama3.2_finetuning/)
### 🧑‍🏫 AI Agent Framework Crash Courses

- Ma’lumotnoma · framework darsi. [Google ADK Crash Course](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/ai_agent_framework_crash_course/google_adk_crash_course/)
- Ma’lumotnoma · framework darsi. [OpenAI Agents SDK Crash Course](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/ai_agent_framework_crash_course/openai_sdk_crash_course/)
