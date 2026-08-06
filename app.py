from flask import Flask, render_template, request, redirect, url_for
import subprocess
import json
import sqlite3


app = Flask(__name__)
current_process = None
current_url = None
current_station_name = None
current_error = None
is_paused = False


def init_db():
    conn = sqlite3.connect('radio_stations.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS stations
                 (id INTEGER PRIMARY KEY, url TEXT, station_name TEXT)''')
    conn.commit()
    conn.close()


def check_player_alive():
    """Check if the player process is still running. Clean up if it died."""
    global current_process, current_url, current_station_name, is_paused
    if current_process is not None:
        poll_result = current_process.poll()
        if poll_result is not None:
            # Process has terminated
            current_process = None
            current_url = None
            current_station_name = None
            is_paused = False
            return False
        return True
    return False


def get_player_state():
    """Get current player state for template rendering."""
    global current_error
    playing = check_player_alive()
    state = {
        'is_playing': playing,
        'is_paused': is_paused if playing else False,
        'current_url': current_url if playing else None,
        'station_name': current_station_name if playing else None,
        'error': current_error
    }
    # Clear error after reading it
    current_error = None
    return state


def get_stations():
    """Fetch all saved stations from the database."""
    conn = sqlite3.connect('radio_stations.db')
    c = conn.cursor()
    c.execute("SELECT id, url, station_name FROM stations ORDER BY id DESC")
    stations = c.fetchall()
    conn.close()
    return stations

def fetch_metadata(url):
    try:
        command = [
            "ffprobe", "-i", url,
            "-show_entries", "format_tags=icy-name,icy-genre,icy-url,StreamTitle",
            "-v", "quiet", "-of", "json"
        ]
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        metadata = result.stdout.decode('utf-8').strip()
        
        if metadata:
            metadata_dict = {}
            try:
                metadata_json = json.loads(metadata)
                format_tags = metadata_json.get("format", {}).get("tags", {})
                metadata_dict['station_name'] = format_tags.get('icy-name', 'Unknown')
                metadata_dict['genre'] = format_tags.get('icy-genre', 'Unknown')
                metadata_dict['url'] = format_tags.get('icy-url', 'Unknown')
                metadata_dict['track_title'] = format_tags.get('StreamTitle', 'Unknown')
            except Exception as e:
                metadata_dict = {'error': f"Error parsing metadata: {e}"}
            
            return metadata_dict
        else:
            return {'error': 'No metadata available'}
    except Exception as e:
        return {'error': f"Error fetching metadata: {e}"}

def save_station(url, station_name):
    conn = sqlite3.connect('radio_stations.db')
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM stations WHERE url = ?", (url,))
    if c.fetchone()[0] == 0:
        c.execute("INSERT INTO stations (url, station_name) VALUES (?, ?)", (url, station_name))
        conn.commit()
    conn.close()


def stop_player():
    """Stop the current player process. Internal function, doesn't redirect."""
    global current_process, current_url, current_station_name, is_paused
    process = current_process
    if process:
        try:
            process.stdin.write(b'q')
            process.stdin.flush()
        except (AttributeError, BrokenPipeError, OSError):
            pass  # Process already dead
        try:
            process.terminate()
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            # Do not leave ALSA occupied if the player ignores termination.
            try:
                process.kill()
                process.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                pass
        except OSError:
            pass
    if current_process is process:
        current_process = None
        current_url = None
        current_station_name = None
        is_paused = False


@app.route('/')
def index():
    state = get_player_state()
    stations = get_stations()
    return render_template('index.html',
                           is_playing=state['is_playing'],
                           is_paused=state['is_paused'],
                           current_url=state['current_url'],
                           station_name=state['station_name'],
                           error=state['error'],
                           stations=stations)


@app.route('/play', methods=['POST'])
def play():
    global current_process, current_url, current_station_name, current_error, is_paused
    url = request.form.get('url', '').strip()
    
    if not url:
        current_error = "Please enter a stream URL"
        return redirect(url_for('index'))
    
    # Stop any existing stream first
    stop_player()
    
    try:
        # Fetch metadata to get station name
        metadata = fetch_metadata(url)
        station_name = metadata.get('station_name', 'Unknown')
        
        # Save station to database
        save_station(url, station_name)
        
        # Start the player
        current_process = subprocess.Popen(
            ['omxplayer', url],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        current_url = url
        current_station_name = station_name
        is_paused = False
        
    except FileNotFoundError:
        current_error = "omxplayer not found. Is it installed?"
    except Exception as e:
        current_error = f"Failed to start stream: {str(e)}"
    
    return redirect(url_for('index'))


@app.route('/pause', methods=['POST'])
def pause():
    global current_error, is_paused
    if check_player_alive() and current_process:
        try:
            current_process.stdin.write(b'p')
            current_process.stdin.flush()
            is_paused = not is_paused
        except (BrokenPipeError, OSError):
            current_error = "Player connection lost"
            stop_player()
    return redirect(url_for('index'))


@app.route('/stop', methods=['POST'])
def stop():
    stop_player()
    return redirect(url_for('index'))


@app.route('/api/player/stop', methods=['POST'])
def stop_player_api():
    """Stop radio playback for local integrations such as Shairport Sync."""
    stop_player()
    return '', 204


@app.route('/delete_station/<int:station_id>', methods=['POST'])
def delete_station(station_id):
    conn = sqlite3.connect('radio_stations.db')
    c = conn.cursor()
    c.execute("DELETE FROM stations WHERE id = ?", (station_id,))
    conn.commit()
    conn.close()
    return redirect(url_for('index'))

if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=5001)
