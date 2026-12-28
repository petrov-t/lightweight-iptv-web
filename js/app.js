document.addEventListener('DOMContentLoaded', () => {
    const video = document.getElementById('player');
    const channelListEl = document.getElementById('channel-list');
    const playlistSelect = document.getElementById('playlist-file');
    const channelInfo = document.getElementById('channel-info');
    const searchInput = document.getElementById('channel-search');
    const tabAll = document.getElementById('tab-all');
    const tabFavs = document.getElementById('tab-favs');
    const btnExport = document.getElementById('btn-export');
    const fileImport = document.getElementById('file-import');
    const langSelect = document.getElementById('lang-select');

    let channels = [];
    let currentFilter = 'all';
    let hls = null;
    let currentLang = 'bg'; // Default language

    // Translation Dictionary
    const translations = {
        bg: {
            allChannels: "Всички канали",
            favorites: "Любими ⭐",
            searchPlaceholder: "Търсене на канали...",
            exportFavs: "Експорт на любими",
            importFavs: "Импорт на любими",
            selectChannel: "Изберете канал, за да започнете гледането",
            playlistLabel: "Плейлист:",
            langLabel: "Език:"
        },
        en: {
            allChannels: "All Channels",
            favorites: "Favorites ⭐",
            searchPlaceholder: "Search channels...",
            exportFavs: "Export Favorites",
            importFavs: "Import Favorites",
            selectChannel: "Select a channel to start watching",
            playlistLabel: "Playlist:",
            langLabel: "Lang:"
        }
    };

    let favorites = JSON.parse(localStorage.getItem('iptv_favorites') || '[]');

    const player = new Plyr(video, {
        controls: ['play-large', 'play', 'progress', 'current-time', 'mute', 'volume', 'fullscreen']
    });

    function updateUITranslations() {
        const t = translations[currentLang];
        tabAll.textContent = t.allChannels;
        tabFavs.textContent = t.favorites;
        searchInput.placeholder = t.searchPlaceholder;
        btnExport.textContent = t.exportFavs;
        document.querySelector('label[for="file-import"]').textContent = t.importFavs;
        
        if (channelInfo.textContent.includes("Select") || channelInfo.textContent.includes("Изберете")) {
            channelInfo.textContent = t.selectChannel;
        }
    }

    langSelect.addEventListener('change', (e) => {
        currentLang = e.target.value;
        localStorage.setItem('iptv_lang', currentLang);
        updateUITranslations();
    });

    // Load saved language preference if available
    const savedLang = localStorage.getItem('iptv_lang');
    if (savedLang && translations[savedLang]) {
        currentLang = savedLang;
        langSelect.value = currentLang;
    }
    updateUITranslations();

    async function loadPlaylist(filename) {
        try {
            const response = await fetch(filename);
            const text = await response.text();
            channels = parseM3U(text);
            renderChannelList();
        } catch (error) {
            console.error("Failed to load playlist:", error);
            channelInfo.textContent = currentLang === 'bg' 
                ? "Грешка при зареждане на плейлиста. Проверете пътя или CORS." 
                : "Error loading playlist. Check path or CORS policy.";
        }
    }

    function parseM3U(data) {
        const lines = data.split(/\r?\n/);
        const parsedChannels = [];
        let currentTitle = "Unknown Channel";

        for (let i = 0; i < lines.length; i++) {
            const line = lines[i].trim();
            if (line.startsWith('#EXTINF:')) {
                const commaIndex = line.lastIndexOf(',');
                if (commaIndex !== -1) {
                    currentTitle = line.substring(commaIndex + 1).trim();
                }
            } else if (line && !line.startsWith('#')) {
                parsedChannels.push({
                    title: currentTitle,
                    url: line
                });
                currentTitle = "Unknown Channel";
            }
        }
        return parsedChannels;
    }

    function renderChannelList() {
        channelListEl.innerHTML = '';
        const searchQuery = searchInput.value.toLowerCase();

        let displayList = (currentFilter === 'favs') ? favorites : channels;

        displayList.forEach((channel) => {
            if (searchQuery && !channel.title.toLowerCase().includes(searchQuery)) {
                return;
            }

            const isStarred = favorites.some(fav => fav.url === channel.url);

            const li = document.createElement('li');
            li.className = 'channel-item';
            
            const titleSpan = document.createElement('span');
            titleSpan.className = 'channel-title';
            
            if (currentFilter === 'favs' && channel.playlist) {
                titleSpan.textContent = `[${channel.playlist}] ${channel.title}`;
            } else {
                titleSpan.textContent = channel.title;
            }

            const starBtn = document.createElement('button');
            starBtn.className = `star-btn ${isStarred ? 'starred' : ''}`;
            starBtn.innerHTML = isStarred ? '⭐' : '☆';
            starBtn.title = isStarred ? 'Премахни от любими' : 'Добави в любими';

            starBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                toggleFavorite(channel);
            });

            li.addEventListener('click', () => {
                document.querySelectorAll('.channel-item').forEach(el => el.classList.remove('active'));
                li.classList.add('active');
                playChannel(channel);
            });

            li.appendChild(titleSpan);
            li.appendChild(starBtn);
            channelListEl.appendChild(li);
        });
    }

    function toggleFavorite(channel) {
        const index = favorites.findIndex(fav => fav.url === channel.url);
        if (index > -1) {
            favorites.splice(index, 1);
        } else {
            favorites.push({
                title: channel.title,
                url: channel.url,
                playlist: playlistSelect.value
            });
        }
        localStorage.setItem('iptv_favorites', JSON.stringify(favorites));
        renderChannelList();
    }

    function setPreferredAudioTrack(hlsInstance) {
        const tracks = hlsInstance.audioTracks;
        if (!tracks || tracks.length === 0) return;

        const prefs = ['bg', 'bul', 'en', 'eng'];
        let selectedIndex = -1;

        for (const pref of prefs) {
            selectedIndex = tracks.findIndex(t => {
                const lang = (t.lang || t.language || '').toLowerCase();
                return lang.startsWith(pref);
            });
            if (selectedIndex !== -1) break;
        }

        if (selectedIndex !== -1) {
            hlsInstance.audioTrack = selectedIndex;
        }
    }

    function playChannel(channel) {
        channelInfo.textContent = (currentLang === 'bg' ? 'Възпроизвеждане: ' : 'Playing: ') + channel.title;
        const videoSrc = channel.url;

        if (window.location.protocol === 'https:' && videoSrc.startsWith('http://')) {
            channelInfo.textContent = `⚠️ Warning: GitHub Pages (HTTPS) blocked HTTP stream. Use HTTPS sources.`;
            return;
        }

        if (Hls.isSupported()) {
            if (hls) {
                hls.destroy();
            }
            
            hls = new Hls({
                maxBufferLength: 20,
                maxMaxBufferLength: 40,
                enableWorker: true
            });

            hls.loadSource(videoSrc);
            hls.attachMedia(video);

            hls.on(Hls.Events.MANIFEST_PARSED, () => {
                setPreferredAudioTrack(hls);
                video.play().catch(e => console.log("Autoplay restricted:", e));
            });

            hls.on(Hls.Events.AUDIO_TRACKS_UPDATED, () => {
                setPreferredAudioTrack(hls);
            });

            hls.on(Hls.Events.ERROR, (event, data) => {
                if (data.fatal) {
                    switch (data.type) {
                        case Hls.ErrorTypes.NETWORK_ERROR:
                            hls.startLoad();
                            break;
                        case Hls.ErrorTypes.MEDIA_ERROR:
                            hls.recoverMediaError();
                            break;
                        default:
                            hls.destroy();
                            break;
                    }
                }
            });
        } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
            video.src = videoSrc;
            video.addEventListener('loadedmetadata', () => video.play());
        }
    }

    playlistSelect.addEventListener('change', (e) => loadPlaylist(e.target.value));
    searchInput.addEventListener('input', () => renderChannelList());

    tabAll.addEventListener('click', () => {
        currentFilter = 'all';
        tabAll.classList.add('active');
        tabFavs.classList.remove('active');
        renderChannelList();
    });

    tabFavs.addEventListener('click', () => {
        currentFilter = 'favs';
        tabFavs.classList.add('active');
        tabAll.classList.remove('active');
        renderChannelList();
    });

    btnExport.addEventListener('click', () => {
        const dataStr = "data:text/json;charset=utf-8," + encodeURIComponent(JSON.stringify(favorites, null, 2));
        const downloadAnchor = document.createElement('a');
        downloadAnchor.setAttribute("href", dataStr);
        downloadAnchor.setAttribute("download", "iptv_favorites_backup.json");
        document.body.appendChild(downloadAnchor);
        downloadAnchor.click();
        downloadAnchor.remove();
    });

    fileImport.addEventListener('change', (e) => {
        const file = e.target.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = function(event) {
            try {
                const importedFavs = JSON.parse(event.target.result);
                if (Array.isArray(importedFavs)) {
                    favorites = importedFavs;
                    localStorage.setItem('iptv_favorites', JSON.stringify(favorites));
                    renderChannelList();
                    alert(currentLang === 'bg' ? "Любимите бяха успешно импортирани!" : "Favorites successfully imported!");
                } else {
                    alert("Invalid backup file format.");
                }
            } catch (err) {
                alert("Failed to parse JSON backup file.");
            }
        };
        reader.readAsText(file);
    });

    loadPlaylist(playlistSelect.value);
});