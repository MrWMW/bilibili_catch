import requests
import json
import time
import csv
from urllib.parse import quote
import os
import re
import random
import urllib3
from requests.adapters import HTTPAdapter
from requests.packages.urllib3.util.retry import Retry
import logging
from fake_useragent import UserAgent

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("bilibili_crawler.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# 禁用SSL警告
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class BiliBiliCrawler:
    def __init__(self):
        self.session = self.create_session()
        self.ua = UserAgent()
        self.cookies = {}
        self.request_counter = 0
        self.last_reset_time = time.time()

    def create_session(self):
        """创建带有重试机制的会话"""
        session = requests.Session()

        # 配置重试策略
        retry_strategy = Retry(
            total=5,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET"],
            backoff_factor=1
        )

        # 创建适配器
        adapter = HTTPAdapter(
            pool_connections=20,
            pool_maxsize=20,
            max_retries=retry_strategy
        )

        # 挂载适配器
        session.mount("https://", adapter)
        session.mount("http://", adapter)

        return session

    def load_cookies(self):
        """从文件加载Cookie"""
        try:
            if os.path.exists("bilibili_cookies.json"):
                with open("bilibili_cookies.json", "r") as f:
                    self.cookies = json.load(f)
                    logger.info("从文件加载Cookie成功")
                    return True
        except Exception as e:
            logger.error(f"加载Cookie文件失败: {str(e)}")

        return False

    def save_cookies(self):
        """保存Cookie到文件"""
        try:
            with open("bilibili_cookies.json", "w") as f:
                json.dump(self.cookies, f)
            logger.info("Cookie已保存到文件")
        except Exception as e:
            logger.error(f"保存Cookie失败: {str(e)}")

    def get_cookies_from_browser(self):
        """
        指导用户从浏览器获取Cookie
        返回: 是否成功获取Cookie
        """
        print("\n===== B站Cookie获取指南 =====")
        print("1. 打开浏览器并访问 https://www.bilibili.com")
        print("2. 登录您的B站账号")
        print("3. 按F12打开开发者工具")
        print("4. 切换到Network(网络)标签")
        print("5. 刷新页面(F5)")
        print("6. 点击第一个请求(通常是www.bilibili.com)")
        print("7. 在右侧Headers中找到Cookie字段")
        print("8. 复制整个Cookie字符串")
        print("9. 粘贴到下方输入框中")
        print("============================\n")

        cookie_str = input("请粘贴您的B站Cookie: ").strip()

        if not cookie_str:
            logger.error("未输入Cookie")
            return False

        # 解析Cookie字符串为字典
        try:
            cookie_dict = {}
            for item in cookie_str.split(';'):
                if '=' in item:
                    key, value = item.strip().split('=', 1)
                    cookie_dict[key] = value
            self.cookies = cookie_dict
            self.save_cookies()
            logger.info("Cookie解析成功")
            return True
        except Exception as e:
            logger.error(f"Cookie解析失败: {str(e)}")
            return False

    def check_login_status(self):
        """检查登录状态"""
        if not self.cookies:
            return False

        try:
            url = "https://api.bilibili.com/x/web-interface/nav"
            headers = {
                'User-Agent': self.ua.random,
                'Referer': 'https://www.bilibili.com/',
            }

            response = self.session.get(url, headers=headers, cookies=self.cookies, timeout=10, verify=False)
            if response.status_code == 200:
                data = response.json()
                if data.get('code') == 0 and data.get('data', {}).get('isLogin'):
                    logger.info("登录状态验证成功")
                    return True
        except Exception as e:
            logger.error(f"检查登录状态失败: {str(e)}")

        return False

    def get_headers(self):
        """生成请求头"""
        headers = {
            'User-Agent': self.ua.random,
            'Referer': 'https://www.bilibili.com/',
            'Origin': 'https://www.bilibili.com',
            'Accept': 'application/json',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        }
        return headers

    def intelligent_delay(self):
        """智能延迟策略"""
        base_delay = 1.5
        counter_factor = min(self.request_counter / 10, 3)
        time_factor = min((time.time() - self.last_reset_time) / 1800, 2)
        random_factor = random.uniform(0, 2)

        total_delay = base_delay + counter_factor + time_factor + random_factor

        if self.request_counter % 3 == 0:
            total_delay += random.uniform(2, 5)
            logger.info(f"智能延迟: 请求计数 {self.request_counter}，增加额外延迟")

        logger.info(f"智能延迟: {total_delay:.2f}秒")

        time.sleep(total_delay)
        self.request_counter += 1

        if self.request_counter >= 10:
            self.request_counter = 0
            self.last_reset_time = time.time()
            logger.info("重置请求计数器")

    def clean_title(self, title):
        """清理标题中的HTML标签"""
        title = re.sub(r'<em[^>]*>', '', title)
        title = re.sub(r'</em>', '', title)
        title = re.sub(r'<[^>]+>', '', title)
        return title.strip()

    def format_timestamp(self, timestamp):
        """将时间戳转换为可读格式"""
        try:
            # 处理13位时间戳（毫秒）
            if len(str(timestamp)) == 13:
                timestamp = timestamp / 1000
            # 处理10位时间戳（秒）
            return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(timestamp))
        except:
            return "未知时间"

    def analyze_likes_statistics(self, comments):
        """分析评论点赞统计数据"""
        if not comments:
            logger.warning("没有评论数据可供分析")
            return

        # 提取所有点赞数
        likes = [comment['点赞'] for comment in comments]

        # 基本统计
        total_comments = len(comments)
        total_likes = sum(likes)
        avg_likes = total_likes / total_comments if total_comments > 0 else 0
        max_likes = max(likes) if likes else 0
        min_likes = min(likes) if likes else 0

        # 点赞分布
        like_distribution = {
            '0': 0,
            '1-10': 0,
            '11-100': 0,
            '101-1000': 0,
            '1000+': 0
        }

        for like_count in likes:
            if like_count == 0:
                like_distribution['0'] += 1
            elif 1 <= like_count <= 10:
                like_distribution['1-10'] += 1
            elif 11 <= like_count <= 100:
                like_distribution['11-100'] += 1
            elif 101 <= like_count <= 1000:
                like_distribution['101-1000'] += 1
            else:
                like_distribution['1000+'] += 1

        # 计算百分比
        for key in like_distribution:
            like_distribution[key] = {
                'count': like_distribution[key],
                'percentage': (like_distribution[key] / total_comments * 100) if total_comments > 0 else 0
            }

        # 输出统计结果
        logger.info("===== 评论点赞统计 =====")
        logger.info(f"总评论数: {total_comments}")
        logger.info(f"总点赞数: {total_likes}")
        logger.info(f"平均点赞: {avg_likes:.2f}")
        logger.info(f"最高点赞: {max_likes}")
        logger.info(f"最低点赞: {min_likes}")

        logger.info("点赞分布:")
        for key, value in like_distribution.items():
            logger.info(f"  {key}: {value['count']}条 ({value['percentage']:.2f}%)")

        # 找出点赞最高的评论
        if comments:
            top_comments = sorted(comments, key=lambda x: x['点赞'], reverse=True)[:5]
            logger.info("点赞最高的5条评论:")
            for i, comment in enumerate(top_comments, 1):
                logger.info(f"  {i}. 用户: {comment['用户']}, 点赞: {comment['点赞']}")
                logger.info(f"     内容: {comment['评论'][:50]}...")

        return {
            'total_comments': total_comments,
            'total_likes': total_likes,
            'avg_likes': avg_likes,
            'max_likes': max_likes,
            'min_likes': min_likes,
            'like_distribution': like_distribution
        }

    def bilibili_search(self, keyword, max_pages=5, min_play=10000):
        """搜索Bilibili视频"""
        results = []
        base_url = "https://api.bilibili.com/x/web-interface/wbi/search/type?__refresh__=true&search_type=video&keyword={}&page={}"

        for page in range(1, max_pages + 1):
            url = base_url.format(quote(keyword), page)
            try:
                self.intelligent_delay()

                headers = self.get_headers()
                print("当前搜索视频的url："+url)
                logger.info("当前搜索视频页："+url)
                response = self.session.get(
                    url,
                    headers=headers,
                    cookies=self.cookies,
                    timeout=25,
                    verify=False
                )

                if response.status_code != 200:
                    logger.warning(f"搜索请求失败: HTTP状态码 {response.status_code}")
                    continue

                if 'application/json' not in response.headers.get('Content-Type', ''):
                    logger.warning(f"非JSON响应: {response.text[:200]}")
                    continue

                # 确保响应内容不为空
                if not response.text.strip():
                    logger.warning("响应内容为空，跳过此页")
                    continue

                try:
                    data = response.json()
                except json.JSONDecodeError as e:
                    logger.warning(f"JSON解析失败: {str(e)}")
                    logger.debug(f"响应内容: {response.text[:500]}")
                    continue

                # 确保data不为None
                if data is None:
                    logger.warning("API返回数据为空")
                    continue

                if data.get('code') == 0:
                    # 确保data['data']存在
                    if 'data' not in data:
                        logger.warning("API响应缺少'data'字段")
                        continue

                    # 确保data['data']['result']存在
                    if 'result' not in data['data']:
                        logger.warning("API响应缺少'result'字段")
                        continue

                    for item in data['data']['result']:
                        play_count = item.get('play', 0)

                        if isinstance(play_count, str):
                            if '万' in play_count:
                                play_count = float(play_count.replace('万', '')) * 10000
                            elif '亿' in play_count:
                                play_count = float(play_count.replace('亿', '')) * 100000000
                            play_count = int(play_count)

                        if play_count >= min_play:
                            title = self.clean_title(item.get('title', ''))
                            bvid = item.get('bvid', '')

                            # 获取视频发布时间
                            pubdate = item.get('pubdate', 0)
                            publish_time = self.format_timestamp(pubdate)

                            video_info = {
                                'title': title,
                                'url': f"https://www.bilibili.com/video/{bvid}",
                                'up主': item.get('author', ''),
                                'bv号': bvid,
                                '播放量': play_count,
                                'aid': item.get('aid'),
                                '发布时间': publish_time
                            }
                            results.append(video_info)
                else:
                    logger.warning(f"API返回错误: {data.get('message', '未知错误')}")
            except Exception as e:
                logger.error(f"搜索请求失败: {str(e)}")
                break

        return results

    def get_video_comments(self, bvid, aid, max_comments=50):
        """获取指定视频的评论（按热度排序）"""
        comments = []
        page = 1
        retry_count = 0
        max_retries = 3

        # 关键修改：将排序方式从按时间排序改为按热度排序
        sort_type = 1  # 1表示按热度排序

        while len(comments) < max_comments and retry_count < max_retries:
            # 修改排序参数为sort=1（按热度排序）
            comments_url = f"https://api.bilibili.com/x/v2/reply?type=1&oid={aid}&pn={page}&sort={sort_type}"
            try:
                self.intelligent_delay()

                headers = self.get_headers()
                logger.info(f"请求评论页: {comments_url}")
                response = self.session.get(
                    comments_url,
                    headers=headers,
                    cookies=self.cookies,
                    timeout=25,
                    verify=False
                )

                if response.status_code != 200:
                    logger.warning(
                        f"评论请求失败: HTTP状态码 {response.status_code} (重试 {retry_count + 1}/{max_retries})")
                    retry_count += 1
                    time.sleep(5)
                    continue

                if 'application/json' not in response.headers.get('Content-Type', ''):
                    logger.warning(f"非JSON响应: {response.text[:200]} (重试 {retry_count + 1}/{max_retries})")
                    retry_count += 1
                    time.sleep(5)
                    continue

                # 确保响应内容不为空
                if not response.text.strip():
                    logger.warning(f"响应内容为空 (重试 {retry_count + 1}/{max_retries})")
                    retry_count += 1
                    time.sleep(5)
                    continue

                try:
                    data = response.json()
                except json.JSONDecodeError as e:
                    logger.warning(f"JSON解析失败: {str(e)} (重试 {retry_count + 1}/{max_retries})")
                    logger.debug(f"响应内容: {response.text[:500]}")
                    retry_count += 1
                    time.sleep(5)
                    continue

                # 确保data不为None
                if data is None:
                    logger.warning(f"解析JSON失败，数据为None (重试 {retry_count + 1}/{max_retries})")
                    retry_count += 1
                    time.sleep(5)
                    continue

                # 确保data有'code'字段
                if 'code' not in data:
                    logger.warning(f"API响应缺少'code'字段 (重试 {retry_count + 1}/{max_retries})")
                    logger.debug(f"响应数据: {data}")
                    retry_count += 1
                    time.sleep(5)
                    continue

                if data.get('code') == 0:
                    # 确保data有'data'字段
                    if 'data' not in data:
                        logger.warning(f"API响应缺少'data'字段 (重试 {retry_count + 1}/{max_retries})")
                        retry_count += 1
                        time.sleep(5)
                        continue

                    # 获取置顶评论（如果有）
                    top_replies = []
                    if 'top' in data['data'] and data['data']['top'] is not None:
                        top_replies = data['data']['top'].get('replies', [])

                    # 获取普通评论
                    replies = data['data'].get('replies', [])

                    # 合并置顶评论和普通评论
                    all_replies = top_replies + replies

                    if not all_replies:
                        logger.info(f"没有更多评论 (页面 {page})")
                        break

                    logger.info(
                        f"第 {page} 页获取到 {len(all_replies)} 条评论 (置顶: {len(top_replies)}, 普通: {len(replies)})")

                    for reply in all_replies:
                        try:
                            # 确保reply不为None
                            if reply is None:
                                logger.warning("遇到空评论，跳过")
                                continue

                            # 获取用户信息
                            user_info = reply.get('member', {})
                            user_name = user_info.get('uname', '未知用户')

                            # 获取评论内容
                            content_info = reply.get('content', {})
                            message = content_info.get('message', '')

                            # 获取点赞数，确保是整数类型
                            like_count = reply.get('like', 0)
                            if isinstance(like_count, str):
                                # 如果点赞数是字符串，尝试转换为整数
                                try:
                                    like_count = int(like_count)
                                except ValueError:
                                    like_count = 0
                                    logger.warning(f"点赞数格式异常: {reply.get('like')}")

                            # 获取评论发布时间
                            ctime = reply.get('ctime', 0)
                            comment_time = self.format_timestamp(ctime)

                            # 获取评论ID
                            comment_id = reply.get('rpid', 0)

                            # 检查是否为置顶评论
                            is_top = reply.get('is_top', False)

                            comment = {
                                '评论ID': comment_id,
                                '用户': user_name,
                                '评论': message,
                                '点赞': like_count,
                                '发布时间': comment_time,
                                'bv号': bvid,
                                '是否置顶': '是' if is_top else '否'
                            }
                            comments.append(comment)

                            if len(comments) >= max_comments:
                                logger.info(f"已达到最大评论数 {max_comments}")
                                break

                        except Exception as e:
                            logger.error(f"处理评论时发生错误: {str(e)}")
                            logger.debug(f"问题评论数据: {reply}")
                            continue

                    page += 1
                    retry_count = 0

                    # 添加点赞统计信息
                    if comments:
                        likes = [c['点赞'] for c in comments]
                        total_likes = sum(likes)
                        avg_likes = total_likes / len(likes) if likes else 0
                        max_likes = max(likes) if likes else 0
                        logger.info(f"当前点赞统计: 总数={total_likes}, 平均={avg_likes:.2f}, 最高={max_likes}")

                else:
                    error_msg = data.get('message', '未知错误')
                    logger.warning(f"获取评论失败: {error_msg} (重试 {retry_count + 1}/{max_retries})")

                    if data.get('code') == -412:
                        logger.warning("触发B站反爬机制，增加延迟")
                        time.sleep(15)

                    retry_count += 1
                    time.sleep(10)
            except Exception as e:
                logger.error(f"评论请求异常: {type(e).__name__} - {str(e)} (重试 {retry_count + 1}/{max_retries})")
                retry_count += 1
                time.sleep(8)

        return comments[:max_comments]

    def save_to_csv(self, data, filename, fieldnames):
        """保存数据到CSV文件"""
        os.makedirs(os.path.dirname(filename), exist_ok=True)
        with open(filename, 'w', encoding='utf-8-sig', newline='') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(data)
        logger.info(f"已保存 {len(data)} 条数据到 {filename}")

        # 如果是评论数据，进行点赞统计分析
        if '点赞' in fieldnames:
            self.analyze_likes_statistics(data)

    def run(self, keyword):
        """运行爬虫"""
        # 尝试加载保存的Cookie
        if not self.load_cookies() or not self.check_login_status():
            logger.warning("未检测到有效Cookie或Cookie已失效")
            if not self.get_cookies_from_browser():
                logger.error("无法获取有效Cookie，程序退出")
                return

        logger.info(f"开始搜索'{keyword}'相关的视频（播放量1万以上）...")
        videos = self.bilibili_search(keyword, max_pages=5, min_play=10000)

        if not videos:
            logger.warning(f"未找到'{keyword}'相关的视频（播放量1万以上）")
            return

        # 保存视频信息
        video_filename = f"results/{keyword}_视频信息.csv"
        video_fields = ['title', 'url', 'up主', 'bv号', '播放量', 'aid', '发布时间']
        self.save_to_csv(videos, video_filename, video_fields)

        # 获取播放量最高的20个视频
        top_videos = sorted(videos, key=lambda x: x['播放量'], reverse=True)[:20]
        logger.info(f"\n找到播放量最高的 {len(top_videos)} 个视频:")
        for idx, video in enumerate(top_videos):
            logger.info(f"{idx + 1}. {video['title']} - 播放量: {video['播放量']} - 发布时间: {video['发布时间']}")

        # 获取评论
        all_comments = []
        logger.info("\n开始获取视频评论（按热度排序）...")
        for video in top_videos:
            title = video['title']
            bvid = video['bv号']
            aid = video.get('aid')

            logger.info(f"\n===== 获取视频 '{title}' ({bvid}) 的评论 =====")
            logger.info(f"视频发布时间: {video['发布时间']}")

            if not aid:
                logger.warning(f"  警告: 视频 {bvid} 没有aid信息，跳过评论获取")
                continue

            comments = self.get_video_comments(bvid, aid, max_comments=50)
            all_comments.extend(comments)
            logger.info(f"  已获取 {len(comments)} 条评论")

            # 每处理3个视频后增加额外延迟
            if len(all_comments) > 0 and len(all_comments) % 3 == 0:
                extra_delay = 8 + random.uniform(0, 4)
                logger.info(f"已处理 {len(all_comments)} 条评论，增加额外延迟 {extra_delay:.1f} 秒")
                time.sleep(extra_delay)

        # 保存评论
        comment_filename = f"results/{keyword}_视频评论.csv"
        comment_fields = ['评论ID', '用户', '评论', '点赞', '发布时间', 'bv号', '是否置顶']
        self.save_to_csv(all_comments, comment_filename, comment_fields)

        logger.info("\n任务完成!")


if __name__ == "__main__":
    crawler = BiliBiliCrawler()
    keyword = input("请输入要搜索的关键字: ")
    crawler.run(keyword)