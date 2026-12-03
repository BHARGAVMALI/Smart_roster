from flask import Flask, render_template, request, jsonify, Response, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import sqlite3, os, calendar, csv, io
from datetime import date, datetime, timedelta

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'change-this-demo-secret-before-deployment')
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, 'data')
DB_PATH = os.path.join(DATA_DIR, 'roster.db')


def db():
    os.makedirs(DATA_DIR, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys = ON')
    return con


def audit(con, action, detail, actor='Demo Admin'):
    con.execute('INSERT INTO audit_logs(actor, action, detail, created_at) VALUES(?,?,?,?)',
                (actor, action, detail, datetime.now().isoformat(timespec='seconds')))


def has_column(con, table, column):
    return column in [r['name'] for r in con.execute(f'PRAGMA table_info({table})').fetchall()]


def init_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    with db() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS pods(id INTEGER PRIMARY KEY, name TEXT NOT NULL, lead TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS employees(
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE, pod_id INTEGER REFERENCES pods(id),
            active INTEGER DEFAULT 1, skills TEXT DEFAULT 'Customer Support,NDR,Abandoned Cart',
            weekly_off INTEGER DEFAULT 6, preferred_shift TEXT DEFAULT 'Any', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS brands(id INTEGER PRIMARY KEY, name TEXT NOT NULL, pod_id INTEGER REFERENCES pods(id));
        CREATE TABLE IF NOT EXISTS processes(
            id INTEGER PRIMARY KEY, brand_id INTEGER REFERENCES brands(id), name TEXT NOT NULL,
            rule TEXT NOT NULL DEFAULT '365', min_staff INTEGER NOT NULL DEFAULT 1,
            shift_name TEXT DEFAULT 'General', shift_start TEXT DEFAULT '09:00', shift_end TEXT DEFAULT '18:00');
        CREATE TABLE IF NOT EXISTS assignments(
            id INTEGER PRIMARY KEY, employee_id INTEGER REFERENCES employees(id), process_id INTEGER REFERENCES processes(id),
            UNIQUE(employee_id, process_id));
        CREATE TABLE IF NOT EXISTS time_off(
            id INTEGER PRIMARY KEY, employee_id INTEGER REFERENCES employees(id), day TEXT NOT NULL,
            kind TEXT NOT NULL, status TEXT DEFAULT 'Approved', note TEXT DEFAULT '', UNIQUE(employee_id, day));
        CREATE TABLE IF NOT EXISTS holidays(day TEXT PRIMARY KEY, name TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS roster(
            id INTEGER PRIMARY KEY, employee_id INTEGER REFERENCES employees(id), process_id INTEGER REFERENCES processes(id),
            day TEXT NOT NULL, status TEXT NOT NULL, note TEXT DEFAULT '', UNIQUE(employee_id, process_id, day));
        CREATE TABLE IF NOT EXISTS audit_logs(
            id INTEGER PRIMARY KEY, actor TEXT, action TEXT, detail TEXT, created_at TEXT);
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY, username TEXT UNIQUE, password_hash TEXT, role TEXT DEFAULT 'manager', employee_id INTEGER);
        ''')
        # Migrate databases created by the first prototype.
        weekly_off_was_missing = not has_column(c, 'employees', 'weekly_off')
        migrations = {
            'employees': [('skills', "TEXT DEFAULT 'Customer Support,NDR,Abandoned Cart'"), ('weekly_off', 'INTEGER DEFAULT 6'), ('preferred_shift', "TEXT DEFAULT 'Any'"), ('created_at', 'TEXT')],
            'processes': [('shift_name', "TEXT DEFAULT 'General'"), ('shift_start', "TEXT DEFAULT '09:00'"), ('shift_end', "TEXT DEFAULT '18:00'")],
            'time_off': [('status', "TEXT DEFAULT 'Approved'"), ('note', "TEXT DEFAULT ''")],
            'roster': [('note', "TEXT DEFAULT ''")]
        }
        for table, cols in migrations.items():
            for col, definition in cols:
                if not has_column(c, table, col):
                    c.execute(f'ALTER TABLE {table} ADD COLUMN {col} {definition}')
        if c.execute('SELECT COUNT(*) FROM pods').fetchone()[0] == 0:
            pods = [('North Pod','Aarav Mehta'),('Central Pod','Diya Shah'),('South Pod','Kabir Rao')]
            c.executemany('INSERT INTO pods(name,lead) VALUES(?,?)', pods)
            names = ['Aarav Patel','Isha Nair','Rohan Shah','Meera Joshi','Arjun Desai','Anaya Rao','Vivaan Mehta','Sara Khan','Aditya Iyer','Kiara Shah','Reyansh Kulkarni','Myra Patil','Ayaan Gupta','Saanvi Das','Dhruv Menon','Aadhya Jain','Ishaan Roy','Pari Kapoor','Kabir Sethi','Tara Bose','Neil Thomas','Riya Sen','Yash Malhotra','Mira Pillai','Dev Khanna','Nisha Reddy','Omkar Pawar','Aditi Ghosh','Kunal Bhat','Zoya Ali']
            for i, name in enumerate(names):
                c.execute('INSERT INTO employees(name,email,pod_id,weekly_off,skills) VALUES(?,?,?,?,?)',
                          (name, name.lower().replace(' ','.')+'@example.com', i%3+1, i%7,
                           'Customer Support,NDR,Abandoned Cart'))
            brands = ['BloomCart','UrbanNest','DailyDose','PetPals','GlowTheory','FreshRoute','HomeHarbor','FitFuel','LittleLeaf','NovaStyle']
            for i, brand in enumerate(brands):
                c.execute('INSERT INTO brands(name,pod_id) VALUES(?,?)', (brand, i%3+1))
            process_names = ['Customer Support','Abandoned Cart','NDR']
            for bi in range(10):
                for pi, pname in enumerate(process_names):
                    shift_idx = (bi*3+pi) % 3
                    shifts = [('Morning','06:00','14:00'),('General','14:00','22:00'),('Night','22:00','06:00')]
                    shift = shifts[shift_idx]
                    rule = ['365','no_holidays','weekdays'][(bi+pi)%3]
                    c.execute('INSERT INTO processes(brand_id,name,rule,min_staff,shift_name,shift_start,shift_end) VALUES(?,?,?,?,?,?,?)',
                              (bi+1,pname,rule,1,*shift))
                    pid = c.execute('SELECT last_insert_rowid()').fetchone()[0]
                    # Two cross-trained resources per process; the second is offset to spread weekly offs.
                    e1 = (bi*3+pi) % 30 + 1
                    e2 = (e1+10-1) % 30 + 1
                    c.execute('INSERT OR IGNORE INTO assignments(employee_id,process_id) VALUES(?,?)',(e1,pid))
                    c.execute('INSERT OR IGNORE INTO assignments(employee_id,process_id) VALUES(?,?)',(e2,pid))
            today = date.today()
            for emp, offset, kind in [(2,5,'Leave'),(7,9,'Comp-off'),(26,12,'Leave'),(14,18,'Leave')]:
                c.execute('INSERT OR IGNORE INTO time_off(employee_id,day,kind,status) VALUES(?,?,?,?)',
                          (emp,(today+timedelta(days=offset)).isoformat(),kind,'Approved'))
            c.execute('INSERT OR IGNORE INTO users(username,password_hash,role) VALUES(?,?,?)',
                      ('admin',generate_password_hash('Roster@123'),'admin'))
            audit(c,'Demo data created','Created 30 sample employees, 10 brands, 30 processes and sample assignments.')
        elif c.execute('SELECT COUNT(*) FROM users').fetchone()[0] == 0:
            c.execute('INSERT INTO users(username,password_hash,role) VALUES(?,?,?)',
                      ('admin',generate_password_hash('Roster@123'),'admin'))
        # Upgrade earlier demo databases: spread weekly offs, add a second resource per process,
        # and stagger process shifts so a person is not double-booked by default.
        if weekly_off_was_missing:
            c.execute('UPDATE employees SET weekly_off=(id-1)%7')
        shift_defs = [('Morning','06:00','14:00'),('General','14:00','22:00'),('Night','22:00','06:00')]
        for pr in c.execute('SELECT id FROM processes').fetchall():
            idx = (pr['id'] - 1) % 3
            shift = shift_defs[idx]
            c.execute('UPDATE processes SET shift_name=?,shift_start=?,shift_end=? WHERE id=?', (*shift,pr['id']))
            count = c.execute('SELECT COUNT(*) FROM assignments WHERE process_id=?',(pr['id'],)).fetchone()[0]
            if count < 2:
                first = (pr['id'] - 1) % 30 + 1
                second = (first + 9) % 30 + 1
                existing = {r[0] for r in c.execute('SELECT employee_id FROM assignments WHERE process_id=?',(pr['id'],)).fetchall()}
                for candidate in (first, second):
                    if len(existing) >= 2: break
                    if candidate not in existing:
                        c.execute('INSERT OR IGNORE INTO assignments(employee_id,process_id) VALUES(?,?)',(candidate,pr['id']))
                        existing.add(candidate)


def rows(sql, args=()):
    with db() as c:
        return [dict(r) for r in c.execute(sql,args).fetchall()]


def api_error(message, code=400):
    return jsonify(ok=False, error=message), code


@app.route('/')
def index():
    return render_template('index.html')


@app.get('/api/overview')
def overview():
    return jsonify({
        'employees': rows('SELECT e.*,p.name pod FROM employees e LEFT JOIN pods p ON p.id=e.pod_id ORDER BY e.active DESC,e.name'),
        'brands': rows('SELECT b.*,p.name pod FROM brands b LEFT JOIN pods p ON p.id=b.pod_id ORDER BY b.name'),
        'processes': rows('SELECT pr.*,b.name brand FROM processes pr JOIN brands b ON b.id=pr.brand_id ORDER BY b.name,pr.name'),
        'assignments': rows('SELECT a.*,e.name employee,pr.name process,b.name brand FROM assignments a JOIN employees e ON e.id=a.employee_id JOIN processes pr ON pr.id=a.process_id JOIN brands b ON b.id=pr.brand_id'),
        'pods': rows('SELECT * FROM pods ORDER BY name'),
        'time_off': rows('SELECT t.*,e.name employee FROM time_off t JOIN employees e ON e.id=t.employee_id ORDER BY day DESC'),
        'holidays': rows('SELECT * FROM holidays ORDER BY day'),
        'audit': rows('SELECT * FROM audit_logs ORDER BY id DESC LIMIT 12')
    })


@app.post('/api/employees')
def save_employee():
    d=request.get_json(silent=True) or {}
    name=(d.get('name') or '').strip(); email=(d.get('email') or '').strip().lower()
    if not name or not email or '@' not in email: return api_error('Enter a valid employee name and email.')
    try:
        with db() as c:
            if d.get('id'):
                c.execute('UPDATE employees SET name=?,email=?,pod_id=?,skills=?,weekly_off=?,preferred_shift=?,active=? WHERE id=?',
                          (name,email,d.get('pod_id'),d.get('skills',''),int(d.get('weekly_off',6)),d.get('preferred_shift','Any'),int(d.get('active',1)),d['id']))
                audit(c,'Employee updated',f'{name} profile updated.')
            else:
                c.execute('INSERT INTO employees(name,email,pod_id,skills,weekly_off,preferred_shift) VALUES(?,?,?,?,?,?)',
                          (name,email,d.get('pod_id'),d.get('skills',''),int(d.get('weekly_off',6)),d.get('preferred_shift','Any')))
                audit(c,'Employee added',f'{name} added to the team.')
        return jsonify(ok=True)
    except sqlite3.IntegrityError: return api_error('That email address is already in use.')


@app.post('/api/assignments')
def add_assignment():
    d=request.get_json(silent=True) or {}
    try:
        with db() as c:
            c.execute('INSERT OR IGNORE INTO assignments(employee_id,process_id) VALUES(?,?)',(int(d['employee_id']),int(d['process_id'])))
            audit(c,'Assignment added',f"Employee {d['employee_id']} assigned to process {d['process_id']}.")
        return jsonify(ok=True)
    except (KeyError,ValueError,sqlite3.Error) as e: return api_error(str(e))


@app.post('/api/time-off')
def add_time_off():
    d=request.get_json(silent=True) or {}
    if not d.get('employee_id') or not d.get('day'): return api_error('Select an employee and date.')
    kind=d.get('kind','Leave')
    if kind not in ('Leave','Comp-off'): return api_error('Choose Leave or Comp-off.')
    try: datetime.strptime(d['day'],'%Y-%m-%d')
    except ValueError: return api_error('Date must be in YYYY-MM-DD format.')
    with db() as c:
        c.execute('INSERT OR REPLACE INTO time_off(employee_id,day,kind,status,note) VALUES(?,?,?,?,?)',
                  (int(d['employee_id']),d['day'],kind,d.get('status','Approved'),d.get('note','')))
        audit(c,'Availability recorded',f"{kind} for employee {d['employee_id']} on {d['day']} ({d.get('status','Approved')}).")
    return jsonify(ok=True)


@app.post('/api/holidays')
def add_holiday():
    d=request.get_json(silent=True) or {}
    if not d.get('day') or not (d.get('name') or '').strip(): return api_error('Enter a holiday name and date.')
    with db() as c:
        c.execute('INSERT OR REPLACE INTO holidays(day,name) VALUES(?,?)',(d['day'],d['name'].strip()))
        audit(c,'Holiday added',f"{d['name']} on {d['day']}.")
    return jsonify(ok=True)


def overlaps(start1,end1,start2,end2):
    # Compare recurring clock-time intervals, including shifts that cross midnight.
    def interval(start, end):
        a = int(start[:2]) * 60 + int(start[3:5])
        b = int(end[:2]) * 60 + int(end[3:5])
        if b <= a: b += 1440
        return a, b
    a1,b1=interval(start1,end1); a2,b2=interval(start2,end2)
    return any(a1 < b2+offset and a2+offset < b1 for offset in (-1440,0,1440))


def get_day_status(c, employee, day, process):
    off = c.execute('SELECT kind,status FROM time_off WHERE employee_id=? AND day=?',(employee['id'],day.isoformat())).fetchone()
    if off and off['status']=='Approved': return 'LEAVE' if off['kind']=='Leave' else 'COMP-OFF', 'Approved time off'
    if day.weekday()==int(employee['weekly_off']): return 'OFF','Configured weekly off'
    holiday=c.execute('SELECT name FROM holidays WHERE day=?',(day.isoformat(),)).fetchone()
    if holiday and process['rule']!='365': return 'HOLIDAY',holiday['name']
    if process['rule']=='weekdays' and day.weekday()>=5: return 'HOLIDAY','Process closed on weekends'
    if process['rule']=='no_holidays' and day.weekday()==6: return 'HOLIDAY','Process closed on Sunday'
    return 'WORKING','Available'


@app.post('/api/generate')
def generate():
    d=request.get_json(silent=True) or {}
    try: year,month=int(d['year']),int(d['month'])
    except (KeyError,ValueError,TypeError): return api_error('Choose a valid year and month.')
    if year<2020 or year>2100 or month<1 or month>12: return api_error('Choose a valid year and month.')
    days=calendar.monthrange(year,month)[1]; issues=[]; suggestions=[]; conflicts=[]
    with db() as c:
        c.execute('DELETE FROM roster WHERE substr(day,1,7)=?',(f'{year:04d}-{month:02d}',))
        processes=[dict(r) for r in c.execute('SELECT pr.*,b.name brand FROM processes pr JOIN brands b ON b.id=pr.brand_id').fetchall()]
        for daynum in range(1,days+1):
            day=date(year,month,daynum); ds=day.isoformat()
            for pr in processes:
                rule=pr['rule']
                operating = rule=='365' or (rule=='no_holidays' and day.weekday()!=6) or (rule=='weekdays' and day.weekday()<5)
                if c.execute('SELECT 1 FROM holidays WHERE day=?',(ds,)).fetchone() and rule!='365': operating=False
                assigned=[dict(r) for r in c.execute('SELECT e.* FROM assignments a JOIN employees e ON e.id=a.employee_id WHERE a.process_id=? AND e.active=1',(pr['id'],)).fetchall()]
                if not assigned: continue
                eligible=[]; statuses={}
                for emp in assigned:
                    status,reason=get_day_status(c,emp,day,pr); statuses[emp['id']]=(status,reason)
                    if status=='WORKING':
                        # Check whether this employee already has another overlapping assignment that day.
                        other=c.execute('''SELECT r.status,pr.shift_start,pr.shift_end,pr.name,b.name brand
                            FROM roster r JOIN processes pr ON pr.id=r.process_id JOIN brands b ON b.id=pr.brand_id
                            WHERE r.employee_id=? AND r.day=? AND r.status='WORKING' AND r.process_id<>?''',
                            (emp['id'],ds,pr['id'])).fetchall()
                        conflict=any(overlaps(pr['shift_start'],pr['shift_end'],x['shift_start'],x['shift_end']) for x in other)
                        if conflict:
                            statuses[emp['id']]=('CONFLICT','Overlapping shift assignment')
                            conflicts.append({'date':ds,'employee':emp['name'],'brand':pr['brand'],'process':pr['name']})
                        else: eligible.append(emp)
                # Existing roster entries for earlier processes on this date are used for conflict detection.
                for emp in assigned:
                    status,reason=statuses[emp['id']]
                    c.execute('INSERT OR REPLACE INTO roster(employee_id,process_id,day,status,note) VALUES(?,?,?,?,?)',
                              (emp['id'],pr['id'],ds,status,reason))
                if not operating:
                    continue
                if len(eligible)<pr['min_staff']:
                    candidates=[]
                    assigned_ids={x['id'] for x in assigned}
                    all_employees=c.execute('SELECT * FROM employees WHERE active=1').fetchall()
                    for candidate in all_employees:
                        if candidate['id'] in assigned_ids: continue
                        skills=[s.strip().lower() for s in (candidate['skills'] or '').split(',')]
                        if pr['name'].lower() not in skills: continue
                        st,_=get_day_status(c,candidate,day,pr)
                        if st!='WORKING': continue
                        if candidate['preferred_shift'] not in (None,'','Any',pr['shift_name']): continue
                        other=c.execute('''SELECT pr.shift_start,pr.shift_end FROM roster r JOIN processes pr ON pr.id=r.process_id
                            WHERE r.employee_id=? AND r.day=? AND r.status='WORKING' ''',(candidate['id'],ds)).fetchall()
                        if any(overlaps(pr['shift_start'],pr['shift_end'],x['shift_start'],x['shift_end']) for x in other): continue
                        candidates.append(dict(candidate))
                    suggestions.append({'date':ds,'brand':pr['brand'],'process':pr['name'],'required':pr['min_staff'],
                                        'available':len(eligible),'candidates':[x['name'] for x in candidates[:3]],
                                        'message':f"{pr['brand']} / {pr['name']}: {len(eligible)} of {pr['min_staff']} required staff available."})
                    issues.append({'date':ds,'brand':pr['brand'],'process':pr['name'],'required':pr['min_staff'],
                                   'available':len(eligible),'message':f"{pr['brand']} / {pr['name']} needs {pr['min_staff']}; {len(eligible)} available."})
        audit(c,'Roster generated',f'Generated {year}-{month:02d}; {len(issues)} coverage gaps and {len(conflicts)} assignment conflicts.')
    return jsonify(ok=True,issues=issues,suggestions=suggestions,conflicts=conflicts,days=days)


@app.get('/api/roster')
def get_roster():
    year=request.args.get('year',type=int); month=request.args.get('month',type=int)
    if not year or not month or month<1 or month>12: return api_error('Choose a valid year and month.')
    return jsonify(rows('''SELECT r.id,r.day,r.status,r.note,e.id employee_id,e.name employee,e.pod_id,b.name brand,pr.id process_id,pr.name process,pr.shift_name,pr.shift_start,pr.shift_end,p.name pod
        FROM roster r JOIN employees e ON e.id=r.employee_id JOIN processes pr ON pr.id=r.process_id
        JOIN brands b ON b.id=pr.brand_id LEFT JOIN pods p ON p.id=e.pod_id
        WHERE substr(r.day,1,7)=? ORDER BY r.day,b.name,pr.name,e.name''',(f'{year:04d}-{month:02d}',)))


@app.post('/api/roster/status')
def update_status():
    d=request.get_json(silent=True) or {}; status=d.get('status')
    if status not in ('WORKING','OFF','LEAVE','COMP-OFF'): return api_error('Choose a valid status.')
    try:
        with db() as c:
            cur=c.execute('UPDATE roster SET status=?,note=? WHERE employee_id=? AND process_id=? AND day=?',
                          (status,'Manually changed',int(d['employee_id']),int(d['process_id']),d['day']))
            if cur.rowcount==0: return api_error('Roster entry not found. Generate the roster first.',404)
            audit(c,'Roster manually edited',f"Employee {d['employee_id']} · process {d['process_id']} · {d['day']} set to {status}.")
        return jsonify(ok=True)
    except (KeyError,ValueError,sqlite3.Error) as e: return api_error(str(e))


@app.get('/api/export.csv')
def export_csv():
    year=request.args.get('year',type=int); month=request.args.get('month',type=int)
    if not year or not month: return api_error('Choose a month to export.')
    data=rows('''SELECT r.day,e.name employee,e.email,b.name brand,pr.name process,pr.shift_name,pr.shift_start,pr.shift_end,r.status,r.note,p.name pod
        FROM roster r JOIN employees e ON e.id=r.employee_id JOIN processes pr ON pr.id=r.process_id
        JOIN brands b ON b.id=pr.brand_id LEFT JOIN pods p ON p.id=e.pod_id
        WHERE substr(r.day,1,7)=? ORDER BY r.day,b.name,pr.name,e.name''',(f'{year:04d}-{month:02d}',))
    output=io.StringIO(); writer=csv.DictWriter(output,fieldnames=list(data[0].keys()) if data else ['day','employee','email','brand','process','shift_name','shift_start','shift_end','status','note','pod'])
    writer.writeheader(); writer.writerows(data)
    return Response('\ufeff'+output.getvalue(),mimetype='text/csv',headers={'Content-Disposition':f'attachment; filename=roster-{year}-{month:02d}.csv'})


@app.post('/api/publish')
def publish_roster():
    d=request.get_json(silent=True) or {}; year=d.get('year'); month=d.get('month')
    count=rows('SELECT COUNT(*) n FROM roster WHERE substr(day,1,7)=?',(f'{int(year):04d}-{int(month):02d}',))[0]['n']
    if not count: return api_error('Generate the roster before publishing it.')
    with db() as c: audit(c,'Roster published',f'Published roster for {year}-{int(month):02d} ({count} entries).')
    return jsonify(ok=True,message=f'Roster marked as published ({count} entries).')


@app.get('/api/audit')
def get_audit(): return jsonify(rows('SELECT * FROM audit_logs ORDER BY id DESC LIMIT 100'))


if __name__ == '__main__':
    init_db()
    print('RosterDesk database:', DB_PATH)
    app.run(host='127.0.0.1',port=5000,debug=True)
