import 'package:caredio_frontend/shared/dio/dio_client.dart';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';

class BookmarkPanel extends StatefulWidget {
  final int sessionId;

  const BookmarkPanel({super.key, required this.sessionId});

  @override
  State<BookmarkPanel> createState() => BookmarkPanelState();
}

class BookmarkPanelState extends State<BookmarkPanel> {
  List<dynamic> _bookmarks = [];
  bool _isLoading = false;

  @override
  void initState() {
    super.initState();
    fetch();
  }

  Future<void> fetch() async {
    setState(() => _isLoading = true);
    try {
      final res = await dio.get(
        '/api/v1/bookmarks?session_id=${widget.sessionId}',
      );
      if (res.data['status'] == 'success') {
        setState(() => _bookmarks = res.data['data']['bookmarks'] ?? []);
      }
    } catch (e) {
      debugPrint('[Bookmark] 조회 오류: $e');
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  Future<void> _delete(int bookmarkId) async {
    try {
      await dio.delete('/api/v1/bookmarks/$bookmarkId');
      await fetch();
    } catch (e) {
      debugPrint('[Bookmark] 삭제 오류: $e');
    }
  }

  void _showEditDialog(dynamic bookmark) {
    final controller = TextEditingController(text: bookmark['note'] ?? '');
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        title: const Text(
          '메모 수정',
          style: TextStyle(fontWeight: FontWeight.bold),
        ),
        content: TextField(
          controller: controller,
          autofocus: true,
          maxLines: 3,
          decoration: InputDecoration(
            hintText: '메모를 입력하세요',
            border: OutlineInputBorder(borderRadius: BorderRadius.circular(8)),
            focusedBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(8),
              borderSide: const BorderSide(color: Color(0xFF005FAA)),
            ),
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('취소', style: TextStyle(color: Colors.grey)),
          ),
          ElevatedButton(
            style: ElevatedButton.styleFrom(
              backgroundColor: const Color(0xFF005FAA),
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(8),
              ),
            ),
            onPressed: () async {
              Navigator.pop(ctx);
              try {
                await dio.patch(
                  '/api/v1/bookmarks/${bookmark['id']}',
                  data: {'note': controller.text},
                );
                await fetch();
              } catch (e) {
                debugPrint('[Bookmark] 수정 오류: $e');
              }
            },
            child: const Text('저장', style: TextStyle(color: Colors.white)),
          ),
        ],
      ),
    );
  }

  String _formatRange(String startAt, String endAt) {
    final start = DateTime.parse(startAt).toLocal();
    final end = DateTime.parse(endAt).toLocal();
    String pad(int v) => v.toString().padLeft(2, '0');
    return '${pad(start.hour)}:${pad(start.minute)}:${pad(start.second)}'
        ' ~ ${pad(end.hour)}:${pad(end.minute)}:${pad(end.second)}';
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(8),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // 헤더
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 8, 8),
            child: Row(
              children: [
                const Icon(Icons.bookmark, size: 18, color: AppColors.pptMain),
                const SizedBox(width: 8),
                const Text(
                  '북마크',
                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
                ),
                const SizedBox(width: 8),
                if (!_isLoading)
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 8,
                      vertical: 2,
                    ),
                    decoration: BoxDecoration(
                      color: AppColors.pptIceBlue,
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Text(
                      '${_bookmarks.length}',
                      style: const TextStyle(
                        fontSize: 12,
                        color: AppColors.pptMain,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                  ),
                const Spacer(),
                IconButton(
                  icon: const Icon(Icons.refresh, size: 18, color: Colors.grey),
                  onPressed: fetch,
                  tooltip: '새로고침',
                ),
              ],
            ),
          ),

          const Divider(height: 1),

          // 목록
          if (_isLoading)
            const Padding(
              padding: EdgeInsets.all(24),
              child: Center(child: CircularProgressIndicator(strokeWidth: 2)),
            )
          else if (_bookmarks.isEmpty)
            const Padding(
              padding: EdgeInsets.all(24),
              child: Center(
                child: Text('북마크가 없습니다', style: TextStyle(color: Colors.grey)),
              ),
            )
          else
            ListView.separated(
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              itemCount: _bookmarks.length,
              separatorBuilder: (_, __) => const Divider(height: 1),
              itemBuilder: (context, i) {
                final bm = _bookmarks[i];
                return Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 16,
                    vertical: 10,
                  ),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            // hrv_metric 뱃지
                            if ((bm['hrv_metric'] ?? '').isNotEmpty) ...[
                              Container(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 6,
                                  vertical: 2,
                                ),
                                decoration: BoxDecoration(
                                  color: const Color(0xFF005FAA),
                                  borderRadius: BorderRadius.circular(4),
                                ),
                                child: Text(
                                  bm['hrv_metric'],
                                  style: const TextStyle(
                                    fontSize: 11,
                                    color: Colors.white,
                                    fontWeight: FontWeight.bold,
                                  ),
                                ),
                              ),
                              const SizedBox(width: 6),
                            ],
                            Row(
                              children: [
                                const Icon(
                                  Icons.access_time,
                                  size: 13,
                                  color: Color(0xFF005FAA),
                                ),
                                const SizedBox(width: 4),
                                Text(
                                  _formatRange(bm['start_at'], bm['end_at']),
                                  style: const TextStyle(
                                    fontSize: 12,
                                    color: Color(0xFF005FAA),
                                    fontWeight: FontWeight.w500,
                                  ),
                                ),
                              ],
                            ),

                            if ((bm['note'] ?? '').isNotEmpty) ...[
                              const SizedBox(height: 4),
                              Text(
                                bm['note'],
                                style: const TextStyle(
                                  fontSize: 13,
                                  color: Colors.black87,
                                ),
                              ),
                            ],
                          ],
                        ),
                      ),
                      Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          IconButton(
                            icon: const Icon(
                              Icons.edit_outlined,
                              size: 18,
                              color: Colors.grey,
                            ),
                            onPressed: () => _showEditDialog(bm),
                            tooltip: '수정',
                            constraints: const BoxConstraints(),
                            padding: const EdgeInsets.all(6),
                          ),
                          IconButton(
                            icon: const Icon(
                              Icons.delete_outline,
                              size: 18,
                              color: Colors.redAccent,
                            ),
                            onPressed: () => _showDeleteConfirm(bm['id']),
                            tooltip: '삭제',
                            constraints: const BoxConstraints(),
                            padding: const EdgeInsets.all(6),
                          ),
                        ],
                      ),
                    ],
                  ),
                );
              },
            ),
        ],
      ),
    );
  }

  void _showDeleteConfirm(int bookmarkId) {
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        title: const Text('북마크 삭제'),
        content: const Text('이 북마크를 삭제할까요?'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('취소', style: TextStyle(color: Colors.grey)),
          ),
          ElevatedButton(
            style: ElevatedButton.styleFrom(
              backgroundColor: Colors.redAccent,
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(8),
              ),
            ),
            onPressed: () {
              Navigator.pop(ctx);
              _delete(bookmarkId);
            },
            child: const Text('삭제', style: TextStyle(color: Colors.white)),
          ),
        ],
      ),
    );
  }
}
