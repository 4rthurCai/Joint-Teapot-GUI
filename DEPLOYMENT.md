# Joint Teapot Online 生产环境部署指南

## 使用Gunicorn部署

### 1. 安装Gunicorn
```bash
pip install gunicorn
```

### 2. 创建Gunicorn配置文件
```python
# gunicorn.conf.py
bind = "0.0.0.0:5000"
workers = 4
worker_class = "sync"
worker_connections = 1000
timeout = 30
keepalive = 5
max_requests = 1000
max_requests_jitter = 100
preload_app = True
```

### 3. 启动服务
```bash
gunicorn -c gunicorn.conf.py app:app
```

## 使用systemd服务

### 1. 创建服务文件
```ini
# /etc/systemd/system/joint-teapot-online.service
[Unit]
Description=Joint Teapot Online
After=network.target

[Service]
User=www-data
Group=www-data
WorkingDirectory=/opt/joint-teapot-online
Environment=PATH=/opt/joint-teapot-online/venv/bin
ExecStart=/opt/joint-teapot-online/venv/bin/gunicorn -c gunicorn.conf.py app:app
ExecReload=/bin/kill -s HUP $MAINPID
Restart=always

[Install]
WantedBy=multi-user.target
```

### 2. 启用服务
```bash
sudo systemctl enable joint-teapot-online
sudo systemctl start joint-teapot-online
```

## Nginx反向代理配置

```nginx
server {
    listen 80;
    server_name your-domain.com;
    
    # 重定向HTTP到HTTPS
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com;
    
    # SSL配置
    ssl_certificate /path/to/certificate.pem;
    ssl_certificate_key /path/to/private.key;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers ECDHE-RSA-AES128-GCM-SHA256:ECDHE-RSA-AES256-GCM-SHA384;
    ssl_prefer_server_ciphers off;
    
    # 安全头
    add_header X-Frame-Options DENY;
    add_header X-Content-Type-Options nosniff;
    add_header X-XSS-Protection "1; mode=block";
    add_header Strict-Transport-Security "max-age=63072000; includeSubDomains; preload";
    
    # 文件上传大小限制
    client_max_body_size 100M;
    
    # 静态文件
    location /static/ {
        alias /opt/joint-teapot-online/static/;
        expires 1y;
        add_header Cache-Control "public, immutable";
    }
    
    # 代理到Gunicorn
    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_redirect off;
        
        # 超时设置
        proxy_connect_timeout 30s;
        proxy_send_timeout 300s;
        proxy_read_timeout 300s;
    }
}
```

## 环境变量配置

### 生产环境.env文件示例
```bash
# 应用配置
FLASK_ENV=production
SECRET_KEY=your-very-secure-secret-key-here

# Canvas配置
CANVAS_DOMAIN_NAME=your-canvas-domain.com
CANVAS_ACCESS_TOKEN=your-canvas-token
CANVAS_COURSE_ID=12345

# Gitea配置
GITEA_DOMAIN_NAME=your-gitea-domain.com
GITEA_ACCESS_TOKEN=your-gitea-token
GITEA_ORG_NAME=your-org

# 其他配置...
```

## 安全建议

### 1. 文件权限
```bash
# 设置正确的文件权限
sudo chown -R www-data:www-data /opt/joint-teapot-online
sudo chmod -R 755 /opt/joint-teapot-online
sudo chmod 600 /opt/joint-teapot-online/.env
```

### 2. 防火墙配置
```bash
# 只允许必要的端口
sudo ufw allow 22    # SSH
sudo ufw allow 80    # HTTP
sudo ufw allow 443   # HTTPS
sudo ufw enable
```

### 3. 备份脚本
```bash
#!/bin/bash
# backup.sh
DATE=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="/backup/joint-teapot-online"

mkdir -p $BACKUP_DIR

# 备份配置文件
cp /opt/joint-teapot-online/.env $BACKUP_DIR/.env_$DATE

# 备份上传文件
tar -czf $BACKUP_DIR/uploads_$DATE.tar.gz /opt/joint-teapot-online/uploads/

# 备份仓库
tar -czf $BACKUP_DIR/repos_$DATE.tar.gz /opt/joint-teapot-online/repos/

# 删除30天前的备份
find $BACKUP_DIR -name "*.tar.gz" -mtime +30 -delete
find $BACKUP_DIR -name ".env_*" -mtime +30 -delete
```

## 监控和日志

### 1. 日志配置
```python
# 在app.py中添加日志配置
import logging
from logging.handlers import RotatingFileHandler

if not app.debug:
    if not os.path.exists('logs'):
        os.mkdir('logs')
    
    file_handler = RotatingFileHandler('logs/joint-teapot-online.log',
                                       maxBytes=10240, backupCount=10)
    file_handler.setFormatter(logging.Formatter(
        '%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]'
    ))
    file_handler.setLevel(logging.INFO)
    app.logger.addHandler(file_handler)
    
    app.logger.setLevel(logging.INFO)
    app.logger.info('Joint Teapot Online startup')
```

### 2. 健康检查
```bash
# health_check.sh
#!/bin/bash
URL="http://localhost:5000/api/status"
RESPONSE=$(curl -s -o /dev/null -w "%{http_code}" $URL)

if [ $RESPONSE -eq 200 ]; then
    echo "Service is healthy"
    exit 0
else
    echo "Service is unhealthy (HTTP $RESPONSE)"
    exit 1
fi
```

## 性能优化

### 1. Redis缓存（可选）
```bash
# 安装Redis
sudo apt-get install redis-server

# Python依赖
pip install redis flask-caching
```

### 2. 数据库连接池
如果使用数据库，配置连接池以提高性能。

### 3. CDN配置
将静态文件部署到CDN以提高加载速度。

## 故障排除

### 1. 检查服务状态
```bash
sudo systemctl status joint-teapot-online
sudo journalctl -u joint-teapot-online -f
```

### 2. 检查端口占用
```bash
sudo netstat -tulpn | grep :5000
```

### 3. 检查权限
```bash
ls -la /opt/joint-teapot-online/
```
