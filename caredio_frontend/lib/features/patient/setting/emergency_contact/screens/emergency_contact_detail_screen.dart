import 'package:caredio_frontend/shared/dio/dio_client.dart';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:dropdown_button2/dropdown_button2.dart';
import 'package:flutter/material.dart';

class EmergencyContactDetailScreen extends StatefulWidget {
  final Map<String, dynamic> contact;

  const EmergencyContactDetailScreen({super.key, required this.contact});

  @override
  State<EmergencyContactDetailScreen> createState() =>
      _EmergencyContactDetailScreenState();
}

class _EmergencyContactDetailScreenState
    extends State<EmergencyContactDetailScreen> {
  late TextEditingController nameController;
  late TextEditingController phoneController;

  final List<String> relationOptions = ['가족', '친구', '동료', '기타'];

  late String selectedRelation;

  bool isEditing = false;

  bool get isFormValid {
    return nameController.text.trim().isNotEmpty &&
        phoneController.text.trim().isNotEmpty &&
        selectedRelation.isNotEmpty;
  }

  @override
  void initState() {
    super.initState();

    nameController = TextEditingController(
      text: widget.contact['contact_name'] ?? '',
    );

    phoneController = TextEditingController(
      text: widget.contact['phone_number'] ?? '',
    );

    selectedRelation = widget.contact['relationship'] ?? '가족';

    nameController.addListener(() {
      setState(() {});
    });

    phoneController.addListener(() {
      setState(() {});
    });
  }

  @override
  void dispose() {
    nameController.dispose();
    phoneController.dispose();
    super.dispose();
  }

  Future<void> updateEmergencyContact() async {
    try {
      await dio.patch(
        '/api/v1/emergency-contacts/${widget.contact['id']}',
        data: {
          "contact_name": nameController.text.trim(),
          "phone_number": phoneController.text.trim(),
          "relationship": selectedRelation,
        },
      );

      if (!mounted) return;

      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text('비상 연락처가 수정되었습니다.')));

      Navigator.pop(context, true);
    } catch (e) {
      debugPrint('비상 연락처 수정 실패: $e');
    }
  }

  Future<void> deleteEmergencyContact() async {
    try {
      await dio.delete('/api/v1/emergency-contacts/${widget.contact['id']}');

      if (!mounted) return;

      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text('비상 연락처가 삭제되었습니다.')));

      Navigator.pop(context, true);
    } catch (e) {
      debugPrint('비상 연락처 삭제 실패: $e');
    }
  }

  void _showDeleteDialog() {
    showDialog(
      context: context,
      builder: (context) {
        return AlertDialog(
          backgroundColor: AppColors.pptBackground,
          title: const Text('비상 연락처 삭제'),
          content: const Text('정말 이 비상 연락처를 삭제하시겠습니까?'),
          actions: [
            TextButton(
              onPressed: () {
                Navigator.pop(context);
              },
              child: const Text(
                '취소',
                style: TextStyle(color: AppColors.pptMain),
              ),
            ),

            TextButton(
              onPressed: () async {
                Navigator.pop(context);

                await deleteEmergencyContact();
              },
              child: const Text(
                '삭제',
                style: TextStyle(color: AppColors.logoRed),
              ),
            ),
          ],
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('비상 연락처'),
        backgroundColor: AppColors.pptBackground,
      ),
      body: Container(
        color: AppColors.pptBackground,
        child: SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              children: [
                Expanded(
                  child: SingleChildScrollView(
                    child: Column(
                      children: [
                        _buildTextField(
                          label: '이름',
                          controller: nameController,
                          hintText: '이름을 입력하세요',
                        ),

                        const SizedBox(height: 20),

                        _buildRelationDropdown(),

                        const SizedBox(height: 20),

                        _buildTextField(
                          label: '전화번호',
                          controller: phoneController,
                          hintText: '전화번호를 입력하세요',
                          keyboardType: TextInputType.phone,
                        ),
                      ],
                    ),
                  ),
                ),

                Row(
                  children: [
                    Expanded(
                      child: SizedBox(
                        height: 52,
                        child: OutlinedButton(
                          onPressed: isEditing ? null : _showDeleteDialog,
                          style: OutlinedButton.styleFrom(
                            side: BorderSide(
                              color: isEditing
                                  ? Colors.grey
                                  : AppColors.logoRed,
                            ),
                          ),
                          child: Text(
                            '삭제',
                            style: TextStyle(
                              color: isEditing
                                  ? Colors.grey
                                  : AppColors.logoRed,
                              fontSize: 16,
                            ),
                          ),
                        ),
                      ),
                    ),

                    const SizedBox(width: 12),

                    Expanded(
                      child: SizedBox(
                        height: 52,
                        child: ElevatedButton(
                          style: ButtonStyle(
                            backgroundColor: WidgetStateProperty.resolveWith((
                              states,
                            ) {
                              if (states.contains(WidgetState.disabled)) {
                                return null;
                              }

                              return AppColors.pptMain;
                            }),
                          ),
                          onPressed: () async {
                            if (isEditing) {
                              await updateEmergencyContact();

                              setState(() {
                                isEditing = false;
                              });
                            } else {
                              setState(() {
                                isEditing = true;
                              });
                            }
                          },
                          child: Text(
                            isEditing ? '완료' : '수정',
                            style: TextStyle(
                              fontSize: 16,
                              color: isFormValid
                                  ? AppColors.pptBackground
                                  : null,
                            ),
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildRelationDropdown() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          '관계',
          style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
        ),

        const SizedBox(height: 8),

        DropdownButtonFormField2<String>(
          value: selectedRelation,
          isExpanded: true,
          items: relationOptions.map((relation) {
            return DropdownMenuItem<String>(
              value: relation,
              child: Text(relation),
            );
          }).toList(),
          onChanged: isEditing
              ? (value) {
                  if (value == null) return;
                  setState(() {
                    selectedRelation = value;
                  });
                }
              : null,
          decoration: InputDecoration(
            border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
            contentPadding: const EdgeInsets.symmetric(horizontal: 16),
          ),
          buttonStyleData: const ButtonStyleData(height: 56),
          dropdownStyleData: DropdownStyleData(
            decoration: BoxDecoration(borderRadius: BorderRadius.circular(12)),
          ),
          menuItemStyleData: const MenuItemStyleData(height: 48),
        ),
      ],
    );
  }

  Widget _buildTextField({
    required String label,
    required TextEditingController controller,
    required String hintText,
    TextInputType keyboardType = TextInputType.text,
  }) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
        ),

        const SizedBox(height: 8),

        TextField(
          controller: controller,
          enabled: isEditing,
          keyboardType: keyboardType,
          decoration: InputDecoration(
            hintText: hintText,
            border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
            contentPadding: const EdgeInsets.symmetric(
              horizontal: 16,
              vertical: 14,
            ),
          ),
        ),
      ],
    );
  }
}
