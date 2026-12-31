import os
import json
import urllib.request
import urllib.error
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed

# Full Multi-Source Playlist Configuration
PLAYLISTS = [
    {
        'sources': [
            'https://raw.githubusercontent.com/iptv-org/iptv/master/streams/bg.m3u',
            'https://iptv-org.github.io/iptv/languages/bul.m3u'
        ],
        'cleaned_file': 'bulgarski_cleaned.m3u'
    },
    {
        'sources': [
            'https://raw.githubusercontent.com/iptv-org/iptv/master/streams/de.m3u',
            'https://iptv-org.github.io/iptv/languages/deu.m3u'
        ],
        'cleaned_file': 'nemski_cleaned.m3u'
    },
    {
        'sources': [
            'https://raw.githubusercontent.com/iptv-org/iptv/master/streams/tr.m3u',
            'https://iptv-org.github.io/iptv/languages/tur.m3u'
        ],
        'cleaned_file': 'turski_cleaned.m3u'
    },
    {
        'sources': [
            'https://raw.githubusercontent.com/iptv-org/iptv/master/streams/gr.m3u',
            'https://iptv-org.github.io/iptv/languages/ell.m3u'
        ],
        'cleaned_file': 'grucki_cleaned.m3u'
    },
    {
        'sources': [
            'https://raw.githubusercontent.com/iptv-org/iptv/master/streams/ro.m3u',
            'https://iptv-org.github.io/iptv/languages/ron.m3u'
        ],
        'cleaned_file': 'rumanski_cleaned.m3u'
    },
    {
        'sources': [
            'https://iptv-org.github.io/iptv/languages/srp.m3u'
        ],
        'cleaned_file': 'srubski_cleaned.m3u'
    },
    {
        'sources': [
            'https://iptv-org.github.io/iptv/regions/eur.m3u'
        ],
        'cleaned_file': 'eur_cleaned.m3u'
    },
    {
        'sources': [
            'https://iptv-org.github.io/iptv/categories/music.m3u'
        ],
        'cleaned_file': 'muzik_cleaned.m3u'
    },
    {
        'sources': [
            'https://iptv-org.github.io/iptv/categories/movies.m3u'
        ],
        'cleaned_file': 'filmi_cleaned.m3u'
    },
    {
        'sources': [
            'https://iptv-org.github.io/iptv/categories/series.m3u'
        ],
        'cleaned_file': 'seriali_cleaned.m3u'
    },
    {
        'sources': [
            'https://iptv-org.github.io/iptv/categories/documentary.m3u'
        ],
        'cleaned_file': 'dokumentalni_cleaned.m3u'
    },
    {
        'sources': [
            'https://iptv-org.github.io/iptv/categories/science.m3u'
        ],
        'cleaned_file': 'nauka_cleaned.m3u'
    }  
]

TIMEOUT_SECONDS = 4     # Max wait time before considering a stream dead
MAX_WORKERS = 25        # Number of streams to test simultaneously in parallel

def test_stream_url(url):
    """Sends a lightweight HTTP request with a User-Agent to verify stream availability."""
    if not url.lower().startswith('https://'):
        return False

    req = urllib.request.Request(
        url,
        headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as response:
            return response.status in [200, 206, 301, 302]
    except Exception:
        return False

def download_to_temp(url):
    """Downloads a remote m3u file to a local temporary file path."""
    try:
        print(f"📥 Downloading remote source: {url}")
        req = urllib.request.Request(
            url,
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        )
        with urllib.request.urlopen(req, timeout=10) as response:
            content = response.read().decode('utf-8', errors='ignore')
            
        fd, temp_path = tempfile.mkstemp(suffix='.m3u')
        os.close(fd)
        with open(temp_path, 'w', encoding='utf-8') as f:
            f.write(content)
        return temp_path
    except Exception as e:
        print(f"❌ Failed to download {url}: {e}")
        return None

def parse_playlist_file(file_path):
    """Parses an m3u file and returns a list of tuples: (extinf_line, url_line)"""
    if not os.path.exists(file_path):
        print(f"⚠️ Warning: File not found -> {file_path}")
        return []

    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        lines = f.readlines()

    entries = []
    current_extinf = None
    i = 0
    
    if lines and lines[0].strip().startswith('#EXTM3U'):
        i = 1

    while i < len(lines):
        line = lines[i].strip()
        if line.startswith('#EXTINF:'):
            current_extinf = line
            i += 1
            while i < len(lines) and (lines[i].strip().startswith('#') or not lines[i].strip()):
                i += 1
            if i < len(lines):
                url_line = lines[i].strip()
                entries.append((current_extinf, url_line))
        i += 1
    return entries

def process_playlist_target(target_item):
    sources = target_item['sources']
    cleaned_filename = target_item['cleaned_file']
    
    if isinstance(sources, str):
        sources = [sources]

    print(f"\n🔍 Processing target binding: {cleaned_filename} (Sources count: {len(sources)})")
    
    all_entries = []
    temp_files_to_clean = []

    # Step 1: Gather entries from all sources
    for src in sources:
        is_remote = src.lower().startswith(('http://', 'https://'))
        target_path = src

        if is_remote:
            temp_path = download_to_temp(src)
            if temp_path:
                temp_files_to_clean.append(temp_path)
                target_path = temp_path
            else:
                continue

        entries = parse_playlist_file(target_path)
        all_entries.extend(entries)

    for tmp in temp_files_to_clean:
        try:
            os.remove(tmp)
        except:
            pass

    # Step 2: Deduplicate and track HTTP vs HTTPS origins
    unique_candidates = []
    seen_urls = set()
    original_http_map = {}  # Maps tested https URL back to its original http URL title/info
    duplicate_count = 0

    for extinf, url_line in all_entries:
        if url_line in seen_urls:
            duplicate_count += 1
            continue
        
        seen_urls.add(url_line)

        lower_url = url_line.lower()
        if lower_url.startswith('https://'):
            unique_candidates.append((extinf, url_line))
        elif lower_url.startswith('http://'):
            upgraded_url = 'https://' + url_line[7:]
            original_http_map[upgraded_url] = url_line
            unique_candidates.append((extinf, upgraded_url))

    print(f"  -> Testing {len(unique_candidates)} candidates using {MAX_WORKERS} concurrent threads...")

    # Step 3: Test streams concurrently using ThreadPoolExecutor for speed
    valid_entries = []
    upgraded_successful_http = []

    def test_worker(item):
        extinf, url_line = item
        if test_stream_url(url_line):
            return (extinf, url_line)
        return None

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(test_worker, item): item for item in unique_candidates}
        for future in as_completed(futures):
            result = future.result()
            if result:
                extinf, url_line = result
                valid_entries.append((extinf, url_line))
                # Check if this valid entry originated from an HTTP link
                if url_line in original_http_map:
                    upgraded_successful_http.append((original_http_map[url_line], url_line, extinf))

    # Step 4: Format new lines content
    new_lines = ['#EXTM3U\n']
    for extinf, url_line in valid_entries:
        if extinf:
            new_lines.append(extinf + '\n')
        new_lines.append(url_line + '\n')

    # Step 5: Check if content changed compared to existing file
    file_existed = os.path.exists(cleaned_filename)
    is_updated = True
    if file_existed:
        with open(cleaned_filename, 'r', encoding='utf-8', errors='ignore') as f:
            old_content = f.read()
        new_content = ''.join(new_lines)
        if old_content == new_content:
            is_updated = False

    # Write fresh cleaned file
    with open(cleaned_filename, 'w', encoding='utf-8') as f:
        f.writelines(new_lines)

    print(f"✨ Saved {cleaned_filename}: Kept {len(valid_entries)} valid streams (Successfully upgraded {len(upgraded_successful_http)} HTTP links to HTTPS).\n")
    return cleaned_filename, is_updated, upgraded_successful_http

if __name__ == '__main__':
    print("🚀 Starting High-Speed Multi-Source IPTV Sync & Validator...")
    metadata = {}
    all_successful_upgrades = []

    for item in PLAYLISTS:
        filename, updated, upgrades = process_playlist_target(item)
        metadata[filename] = updated
        if upgrades:
            all_successful_upgrades.append({
                'playlist': filename,
                'upgrades': upgrades
            })

    # Save metadata JSON so index.html can render update badges
    with open('playlists_meta.json', 'w', encoding='utf-8') as meta_file:
        json.dump(metadata, meta_file, indent=2)

    print("🎉 All playlist targets processed and metadata generated successfully!")

    # Final summary list of HTTP links that successfully supported HTTPS
    print("\n" + "="*70)
    print("📋 SUMMARY REPORT: HTTP LINKS THAT SUCCESSFULLY SUPPORT HTTPS")
    print("="*70)
    
    total_upgraded_count = 0
    for block in all_successful_upgrades:
        print(f"\n📁 Playlist Target: {block['playlist']}")
        for orig_http, new_https, extinf in block['upgrades']:
            total_upgraded_count += 1
            channel_name = extinf.split(',')[-1].strip() if extinf else "Unknown Channel"
            print(f"  • Channel: {channel_name}")
            print(f"    Original HTTP: {orig_http}")
            print(f"    Upgraded HTTPS: {new_https}")

    print("\n" + "="*70)
    print(f"✨ Total HTTP links rescued & verified working over HTTPS: {total_upgraded_count}")
    print("="*70)
