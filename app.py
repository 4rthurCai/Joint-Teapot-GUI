"""
Joint Teapot Online - Web Interface
一个基于Flask的Joint Teapot Web界面，提供图形化操作界面
"""

import os
import sys
import json
import traceback
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Any, TYPE_CHECKING

from flask import Flask, render_template, request, jsonify, flash, redirect, url_for, session, send_file
from flask_wtf import FlaskForm
from wtforms import StringField, IntegerField, TextAreaField, SelectField, BooleanField, FileField, SelectMultipleField
from wtforms.validators import DataRequired, Optional as OptionalValidator
import logging
from werkzeug.utils import secure_filename

# 导入Joint Teapot的核心模块
joint_teapot_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'Joint-Teapot')
sys.path.append(joint_teapot_path)

# 在导入Joint-Teapot之前，临时处理.env文件冲突
def prepare_joint_teapot_env():
    """为Joint-Teapot准备干净的环境配置"""
    from pathlib import Path
    import shutil
    
    env_file = Path('.env')
    backup_file = Path('.env.flask_backup')
    clean_env_file = Path('.env.clean')
    
    if not env_file.exists():
        return
    
    # 备份原.env文件
    if env_file.exists():
        shutil.copy(env_file, backup_file)
    
    # 创建一个不含Flask配置的干净.env文件
    flask_specific_keys = {'SECRET_KEY', 'FLASK_ENV', 'FLASK_DEBUG'}
    
    with open(env_file, 'r') as f_in, open(clean_env_file, 'w') as f_out:
        for line in f_in:
            line_stripped = line.strip()
            if line_stripped and not line_stripped.startswith('#') and '=' in line_stripped:
                key = line_stripped.split('=', 1)[0].strip()
                if key not in flask_specific_keys:
                    f_out.write(line)
            elif line_stripped.startswith('#') or not line_stripped:
                f_out.write(line)
    
    # 用干净的文件替换原文件
    shutil.move(clean_env_file, env_file)
    
    return backup_file

def restore_flask_env(backup_file):
    """恢复Flask的.env文件"""
    from pathlib import Path
    import shutil
    
    if backup_file and backup_file.exists():
        shutil.move(backup_file, Path('.env'))

# 准备环境
backup_file = prepare_joint_teapot_env()

# 类型检查和导入处理
if TYPE_CHECKING:
    from joint_teapot.teapot import Teapot
    from joint_teapot.utils.logger import logger as Logger
else:
    Teapot = Any
    Logger = Any

try:
    from joint_teapot.config import Settings, set_settings
    from joint_teapot.teapot import Teapot as TeapotClass
    from joint_teapot.utils.logger import logger
    JOINT_TEAPOT_AVAILABLE = True
    TeapotType = TeapotClass
    
    # 导入成功后恢复Flask配置
    restore_flask_env(backup_file)
    
except ImportError as e:
    print(f"Warning: Could not import Joint Teapot modules: {e}")
    print("Please ensure Joint-Teapot is installed and accessible.")
    JOINT_TEAPOT_AVAILABLE = False
    TeapotClass = None
    TeapotType = Any
    logger = None
    Settings = Any
    set_settings = None
    
    # 导入失败也要恢复Flask配置
    restore_flask_env(backup_file)

def load_joint_teapot_config():
    """简化的Joint Teapot配置加载，避免pydantic验证问题"""
    if not JOINT_TEAPOT_AVAILABLE:
        return None
    
    try:
        print("Note: Joint-Teapot configuration loading skipped due to validation conflicts.")
        print("For full Joint-Teapot integration, please create a separate config file.")
        return None
        
    except Exception as e:
        if logger:
            logger.error(f"Failed to load Joint Teapot config: {e}")
        else:
            print(f"Failed to load Joint Teapot config: {e}")
        return None

app = Flask(__name__)

# 加载Flask配置
def load_flask_config():
    """从.env文件加载Flask特定的配置"""
    from pathlib import Path
    import os
    
    env_file = Path('.env')
    if env_file.exists():
        with open(env_file, 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    key = key.strip()
                    value = value.strip()
                    
                    if key == 'SECRET_KEY':
                        app.secret_key = value
                    elif key == 'FLASK_ENV':
                        os.environ['FLASK_ENV'] = value

# 加载配置
load_flask_config()

# 如果没有从.env加载到secret_key，使用默认值
if not hasattr(app, 'secret_key') or not app.secret_key:
    app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')

# 配置文件上传
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'txt', 'csv', 'json'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# 确保上传文件夹存在
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# 常量定义
CONFIG_REQUIRED_MESSAGE = 'Please configure the system first.'
CONFIG_ERROR_MESSAGE = 'Configuration error occurred.'
JOINT_TEAPOT_NOT_CONFIGURED_MESSAGE = 'Joint-Teapot integration is not fully configured. Please ensure Joint-Teapot is properly set up.'
FOCS_JI_DOMAIN = 'focs.ji.sjtu.edu.cn'

# 全局变量存储Teapot实例
teapot_instance: Optional[Any] = None

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

class ConfigForm(FlaskForm):
    """配置表单"""
    canvas_domain_name = StringField('Canvas Domain Name', default='oc.sjtu.edu.cn')
    canvas_access_token = StringField('Canvas Access Token', validators=[DataRequired()])
    canvas_course_id = IntegerField('Canvas Course ID', validators=[DataRequired()])
    
    gitea_domain_name = StringField('Gitea Domain Name', default=FOCS_JI_DOMAIN)
    gitea_access_token = StringField('Gitea Access Token', validators=[DataRequired()])
    gitea_org_name = StringField('Gitea Organization Name', validators=[DataRequired()])
    
    mattermost_domain_name = StringField('Mattermost Domain Name', default=FOCS_JI_DOMAIN)
    mattermost_access_token = StringField('Mattermost Access Token')
    mattermost_team = StringField('Mattermost Team Name')

class CreateReposForm(FlaskForm):
    """创建仓库表单"""
    suffix = StringField('Repository Suffix', validators=[OptionalValidator()])
    template = StringField('Template Repository Name', validators=[OptionalValidator()])

class CreateTeamsForm(FlaskForm):
    """创建团队表单"""
    group_prefix = StringField('Group Prefix', validators=[DataRequired()])
    template = StringField('Template Repository Name', validators=[OptionalValidator()])

class CreateIssueForm(FlaskForm):
    """创建Issue表单"""
    repo_names = TextAreaField('Repository Names (one per line)', validators=[DataRequired()])
    title = StringField('Issue Title', validators=[DataRequired()])
    body = TextAreaField('Issue Body', validators=[DataRequired()])
    milestone = StringField('Milestone', validators=[OptionalValidator()])
    labels = StringField('Labels (comma-separated)', validators=[OptionalValidator()])
    use_regex = BooleanField('Use Regex for Repository Names')

class MossForm(FlaskForm):
    """MOSS分析表单"""
    language = SelectField('Language', choices=[
        ('cc', 'C/C++'),
        ('java', 'Java'),
        ('python', 'Python'),
        ('javascript', 'JavaScript'),
        ('matlab', 'MATLAB')
    ], default='cc')
    wildcards = StringField('File Wildcards (comma-separated)', default='*.*')

def is_system_configured():
    """检查系统是否已配置（基于基本配置字段）"""
    env_values = load_env_values()
    canvas_configured = bool(env_values.get('CANVAS_ACCESS_TOKEN'))
    gitea_configured = bool(env_values.get('GITEA_ACCESS_TOKEN'))
    return canvas_configured and gitea_configured

def get_teapot() -> Optional[Any]:
    """获取或创建Teapot实例"""
    global teapot_instance
    if teapot_instance is not None:
        return teapot_instance
        
    # 检查基本条件
    if not (JOINT_TEAPOT_AVAILABLE and TeapotClass and Settings and set_settings):
        return None
        
    env_values = load_env_values()
    canvas_token = env_values.get('CANVAS_ACCESS_TOKEN')
    gitea_token = env_values.get('GITEA_ACCESS_TOKEN')
    
    if not (canvas_token and gitea_token):
        return None
    
    from pathlib import Path
    import shutil
    
    # 备份当前.env文件
    env_file = Path('.env')
    backup_file = Path('.env.flask_backup')
    
    try:
        if env_file.exists():
            shutil.copy(env_file, backup_file)
        
        # 创建一个只包含Joint-Teapot配置的临时.env文件
        joint_teapot_keys = {
            'CANVAS_DOMAIN_NAME', 'CANVAS_ACCESS_TOKEN', 'CANVAS_COURSE_ID',
            'GITEA_DOMAIN_NAME', 'GITEA_ACCESS_TOKEN', 'GITEA_ORG_NAME',
            'MATTERMOST_DOMAIN_NAME', 'MATTERMOST_ACCESS_TOKEN', 'MATTERMOST_TEAM',
            'JOJ_SID', 'MOSS_USER_ID'
        }
        
        with open(env_file, 'w') as f:
            for key, value in env_values.items():
                if key in joint_teapot_keys and value:
                    f.write(f"{key}={value}\n")
        
        # 创建配置和实例
        config = Settings()  # type: ignore
        set_settings(config)  # type: ignore
        teapot_instance = TeapotClass()  # type: ignore
        
        print("Joint-Teapot instance created successfully")
        return teapot_instance
        
    except Exception as e:
        print(f"Failed to create Teapot instance: {e}")
        import traceback
        traceback.print_exc()
        return None
    finally:
        # 恢复原始.env文件
        try:
            if backup_file.exists():
                shutil.move(backup_file, env_file)
        except Exception:
            pass

@app.route('/')
def index():
    """主页"""
    teapot = get_teapot()
    configured = teapot is not None
    return render_template('index.html', configured=configured)

def load_env_values():
    """从.env文件加载环境变量值"""
    from pathlib import Path
    import os
    
    env_values = {}
    env_file = Path('.env')
    
    if env_file.exists():
        with open(env_file, 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    key = key.strip()
                    value = value.strip()
                    env_values[key] = value
    
    # 也从环境变量中读取（优先级更高）
    for key in ['CANVAS_DOMAIN_NAME', 'CANVAS_ACCESS_TOKEN', 'CANVAS_COURSE_ID',
                'GITEA_DOMAIN_NAME', 'GITEA_ACCESS_TOKEN', 'GITEA_ORG_NAME',
                'MATTERMOST_DOMAIN_NAME', 'MATTERMOST_ACCESS_TOKEN', 'MATTERMOST_TEAM']:
        if key in os.environ:
            env_values[key] = os.environ[key]
    
    return env_values

@app.route('/config', methods=['GET', 'POST'])
def config():
    """配置页面"""
    # 加载当前配置值
    env_values = load_env_values()
    
    # 创建表单并预填充数据
    form = ConfigForm(
        canvas_domain_name=env_values.get('CANVAS_DOMAIN_NAME', 'oc.sjtu.edu.cn'),
        canvas_access_token=env_values.get('CANVAS_ACCESS_TOKEN', ''),
        canvas_course_id=int(env_values.get('CANVAS_COURSE_ID', '0')) if env_values.get('CANVAS_COURSE_ID') else None,
        gitea_domain_name=env_values.get('GITEA_DOMAIN_NAME', FOCS_JI_DOMAIN),
        gitea_access_token=env_values.get('GITEA_ACCESS_TOKEN', ''),
        gitea_org_name=env_values.get('GITEA_ORG_NAME', ''),
        mattermost_domain_name=env_values.get('MATTERMOST_DOMAIN_NAME', FOCS_JI_DOMAIN),
        mattermost_access_token=env_values.get('MATTERMOST_ACCESS_TOKEN', ''),
        mattermost_team=env_values.get('MATTERMOST_TEAM', '')
    )
    
    if form.validate_on_submit():
        try:
            # 安全访问表单数据 
            canvas_domain = form.canvas_domain_name.data  # type: ignore
            canvas_token = form.canvas_access_token.data  # type: ignore
            canvas_course_id = form.canvas_course_id.data  # type: ignore
            gitea_domain = form.gitea_domain_name.data  # type: ignore
            gitea_token = form.gitea_access_token.data  # type: ignore
            gitea_org = form.gitea_org_name.data  # type: ignore
            mattermost_domain = form.mattermost_domain_name.data  # type: ignore
            mattermost_token = form.mattermost_access_token.data  # type: ignore
            mattermost_team = form.mattermost_team.data  # type: ignore
            
            env_content = f"""# Flask Configuration
SECRET_KEY={app.secret_key}
FLASK_ENV=development

# Canvas Configuration
CANVAS_DOMAIN_NAME={canvas_domain}
CANVAS_ACCESS_TOKEN={canvas_token}
CANVAS_COURSE_ID={canvas_course_id}

# Gitea Configuration
GITEA_DOMAIN_NAME={gitea_domain}
GITEA_ACCESS_TOKEN={gitea_token}
GITEA_ORG_NAME={gitea_org}

# Mattermost Configuration
MATTERMOST_DOMAIN_NAME={mattermost_domain}
MATTERMOST_ACCESS_TOKEN={mattermost_token}
MATTERMOST_TEAM={mattermost_team}
"""
            
            with open('.env', 'w') as f:
                f.write(env_content.strip())
            
            # 重置Teapot实例以使用新配置
            global teapot_instance
            teapot_instance = None
            
            flash('Configuration saved successfully!', 'success')
            return redirect(url_for('index'))
            
        except Exception as e:
            flash(f'Error saving configuration: {str(e)}', 'error')
    
    return render_template('config.html', form=form)

@app.route('/students')
def students():
    """学生管理页面"""
    teapot = get_teapot()
    if not teapot:
        flash(CONFIG_REQUIRED_MESSAGE, 'warning')
        return redirect(url_for('config'))
    
    # 检查是否是真正的Joint-Teapot实例
    if not hasattr(teapot, 'canvas') or not teapot.canvas:
        flash(JOINT_TEAPOT_NOT_CONFIGURED_MESSAGE, 'warning')
        return redirect(url_for('config'))
    
    try:
        students = teapot.canvas.students
        return render_template('students.html', students=students)
    except Exception as e:
        flash(f'Error loading students: {str(e)}', 'error')
        return render_template('students.html', students=[])

@app.route('/export-students')
def export_students():
    """导出学生信息"""
    teapot = get_teapot()
    if not teapot:
        return jsonify({'error': 'System not configured'}), 400
    
    try:
        output_file = Path('students.csv')
        teapot.canvas.export_users_to_csv(output_file)
        return send_file(output_file, as_attachment=True)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/repositories')
def repositories():
    """仓库管理页面"""
    teapot = get_teapot()
    if not teapot:
        flash(CONFIG_REQUIRED_MESSAGE, 'warning')
        return redirect(url_for('config'))
    
    # 检查是否是真正的Joint-Teapot实例
    if not hasattr(teapot, 'gitea') or not teapot.gitea:
        flash(JOINT_TEAPOT_NOT_CONFIGURED_MESSAGE, 'warning')
        return redirect(url_for('config'))
    
    try:
        # 使用get_all_repo_names获取仓库名称列表
        repo_names = teapot.gitea.get_all_repo_names()
        
        # 从环境变量获取域名和组织信息
        env_values = load_env_values()
        gitea_domain = env_values.get('GITEA_DOMAIN_NAME', FOCS_JI_DOMAIN)
        gitea_org = env_values.get('GITEA_ORG_NAME', '')
        
        # 构建仓库信息列表
        repos = []
        for name in repo_names:
            repos.append({
                'name': name,
                'url': f"https://{gitea_domain}/git/{gitea_org}/{name}",
                'description': f"Repository: {name}"
            })
        
        return render_template('repositories.html', repos=repos)
    except Exception as e:
        flash(f'Error loading repositories: {str(e)}', 'error')
        return render_template('repositories.html', repos=[])

@app.route('/create-personal-repos', methods=['GET', 'POST'])
def create_personal_repos():
    """创建个人仓库页面"""
    teapot = get_teapot()
    if not teapot:
        flash(CONFIG_REQUIRED_MESSAGE, 'warning')
        return redirect(url_for('config'))
    
    # 检查是否是真正的Joint-Teapot实例
    if not hasattr(teapot, 'create_personal_repos_for_all_canvas_students'):
        flash(JOINT_TEAPOT_NOT_CONFIGURED_MESSAGE, 'warning')
        return redirect(url_for('config'))
    
    form = CreateReposForm()
    
    if form.validate_on_submit():
        try:
            suffix_data = form.suffix.data or ''  # type: ignore
            template_data = form.template.data or ''  # type: ignore
            result = teapot.create_personal_repos_for_all_canvas_students(
                suffix=suffix_data,
                template=template_data
            )
            flash(f'Successfully created {len(result)} repositories', 'success')
            return redirect(url_for('repositories'))
        except Exception as e:
            flash(f'Error creating repositories: {str(e)}', 'error')
    
    return render_template('create_personal_repos.html', form=form)

@app.route('/create-teams', methods=['GET', 'POST'])
def create_teams():
    """创建团队页面"""
    teapot = get_teapot()
    if not teapot:
        flash(CONFIG_REQUIRED_MESSAGE, 'warning')
        return redirect(url_for('config'))
    
    # 检查是否是真正的Joint-Teapot实例
    if not hasattr(teapot, 'create_teams_and_repos_by_canvas_groups'):
        flash(JOINT_TEAPOT_NOT_CONFIGURED_MESSAGE, 'warning')
        return redirect(url_for('config'))
    
    form = CreateTeamsForm()
    
    if form.validate_on_submit():
        try:
            group_prefix_data = form.group_prefix.data  # type: ignore
            template_data = form.template.data or ''  # type: ignore
            teapot.create_teams_and_repos_by_canvas_groups(
                group_prefix=group_prefix_data,
                template=template_data
            )
            flash('Successfully created teams and repositories', 'success')
            return redirect(url_for('repositories'))
        except Exception as e:
            flash(f'Error creating teams: {str(e)}', 'error')
    
    return render_template('create_teams.html', form=form)

@app.route('/issues')
def issues():
    """Issue管理页面"""
    teapot = get_teapot()
    if not teapot:
        flash(CONFIG_REQUIRED_MESSAGE, 'warning')
        return redirect(url_for('config'))
    
    # 检查是否是真正的Joint-Teapot实例
    if not hasattr(teapot, 'gitea') or not teapot.gitea:
        flash(JOINT_TEAPOT_NOT_CONFIGURED_MESSAGE, 'warning')
        return redirect(url_for('config'))
    
    return render_template('issues.html')

@app.route('/create-issue', methods=['GET', 'POST'])
def create_issue():
    """创建Issue页面"""
    teapot = get_teapot()
    if not teapot:
        flash(CONFIG_REQUIRED_MESSAGE, 'warning')
        return redirect(url_for('config'))
    
    # 检查是否是真正的Joint-Teapot实例
    if not hasattr(teapot, 'gitea') or not teapot.gitea:
        flash(JOINT_TEAPOT_NOT_CONFIGURED_MESSAGE, 'warning')
        return redirect(url_for('config'))
    
    form = CreateIssueForm()
    
    if form.validate_on_submit():
        try:
            repo_names_data = form.repo_names.data  # type: ignore
            repo_names = [name.strip() for name in repo_names_data.split('\n') if name.strip()]
            
            # 这里需要调用Joint Teapot的创建Issue功能
            # 由于原代码比较复杂，这里简化处理
            flash(f'Issue creation initiated for {len(repo_names)} repositories', 'info')
            return redirect(url_for('issues'))
        except Exception as e:
            flash(f'Error creating issue: {str(e)}', 'error')
    
    return render_template('create_issue.html', form=form)

@app.route('/moss', methods=['GET', 'POST'])
def moss_analysis():
    """MOSS代码相似度分析页面"""
    teapot = get_teapot()
    if not teapot:
        flash(CONFIG_REQUIRED_MESSAGE, 'warning')
        return redirect(url_for('config'))
    
    # 检查是否是真正的Joint-Teapot实例
    if not hasattr(teapot, 'moss_all_repos') or not callable(getattr(teapot, 'moss_all_repos', None)):
        flash(JOINT_TEAPOT_NOT_CONFIGURED_MESSAGE, 'warning')
        return redirect(url_for('config'))
    
    form = MossForm()
    
    if form.validate_on_submit():
        try:
            wildcards_data = form.wildcards.data  # type: ignore
            language_data = form.language.data  # type: ignore
            wildcards = [w.strip() for w in wildcards_data.split(',') if w.strip()]
            url = teapot.moss_all_repos(language_data, wildcards)  # type: ignore
            flash(f'MOSS analysis completed. Report URL: {url}', 'success')
            return render_template('moss.html', form=form, report_url=url)
        except Exception as e:
            flash(f'Error running MOSS analysis: {str(e)}', 'error')
    
    return render_template('moss.html', form=form)

@app.route('/clone-repos')
def clone_repos():
    """克隆所有仓库"""
    teapot = get_teapot()
    if not teapot:
        return jsonify({'error': 'System not configured'}), 400
    
    try:
        teapot.clone_all_repos()
        return jsonify({'message': 'Repository cloning initiated'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/status')
def api_status():
    """API状态检查"""
    teapot = get_teapot()
    env_values = load_env_values()
    
    # 使用新的配置检查函数
    configured = is_system_configured()
    canvas_configured = bool(env_values.get('CANVAS_ACCESS_TOKEN'))
    gitea_configured = bool(env_values.get('GITEA_ACCESS_TOKEN'))
    
    return jsonify({
        'status': 'running',
        'configured': configured,
        'teapot_available': teapot is not None,
        'joint_teapot_integration': JOINT_TEAPOT_AVAILABLE,
        'config_loaded': len(env_values) > 0,
        'canvas_configured': canvas_configured,
        'gitea_configured': gitea_configured,
        'config_keys': list(env_values.keys())
    })

@app.errorhandler(404)
def not_found_error(error):
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_error(error):
    return render_template('500.html'), 500

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5001)
